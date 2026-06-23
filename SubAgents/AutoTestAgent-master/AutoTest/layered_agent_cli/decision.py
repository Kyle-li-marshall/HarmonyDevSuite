import os
from typing import Any
import json

from agents import Agent, Runner, RunConfig, AgentHookContext, RunContextWrapper, ModelResponse, Tool, ModelSettings, RunErrorHandlers, function_tool
from agents.lifecycle import RunHooks
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel
from openai import AsyncOpenAI, AsyncAzureOpenAI
from openai.types.responses import ResponseReasoningItem, ResponseFunctionToolCall

from AutoTest.config import AgentConfig, ModelConfig
from AutoTest.execute_agents.agents_factory import create_agent
from AutoTest.devices.hdc_device import HDCDevice
from AutoTest.logger import logger
from AutoTest.reporter import ReportEvent, EventType, ReportGenerator

from .mcp_tools import get_registered_tools
from .agent_registry import agent_registry
from .skill_manager import SkillManager
from ..converter.script_convertor import ScriptConvertor
from ..utils.utils import normalize_coord
from .knowledge import KnowledgeManager
from .prompt_loader import PLANNER_INSTRUCTIONS, load_prompt


class DecisionHooks(RunHooks):
    """正确实现 agents 框架支持的钩子"""

    def __init__(self, report_generator=None, execute_agent=None):
        """
        Initialize DecisionHooks.

        Args:
            report_generator: Optional report generator for tracking execution
        """
        self.report_generator = report_generator
        self.execute_agent = execute_agent
        self._turn_count = 0

    async def on_agent_start(
            self,
            context: AgentHookContext,
            agent: Agent,
    ) -> None:
        logger.info(f"[{agent.name}] Agent started")
        if self.report_generator:
            self.report_generator.add_event(ReportEvent(
                event_type=EventType.PLANNER_START,
                content=f"Agent {agent.name} started"
            ))
        
    async def on_agent_end(
            self,
            context: AgentHookContext,
            agent: Agent,
            output: Any,
    ) -> None:
        logger.info(f"[{agent.name}] Agent finished with output: {output}")
        if self.report_generator:
            self.report_generator.add_event(ReportEvent(
                event_type=EventType.PLANNER_END,
                content=f"Agent {agent.name} finished",
                data={"output": str(output)}
            ))

    async def on_llm_start(
            self,
            context: RunContextWrapper,
            agent: Agent,
            system_prompt: str | None,
            input_items: list,
    ) -> None:
        logger.info(f"[{agent.name}] Preparing LLM input with screenshot...")

        try:
            executor_agent = agent_registry.get_executor_agent()
            if executor_agent and hasattr(executor_agent, 'device'):
                screenshot = executor_agent.device.get_screenshot(save_to_report=True)

                if screenshot and screenshot.base64_data:
                    # Add screenshot to report
                    if self.report_generator:
                        self.report_generator.add_event(ReportEvent(
                            event_type=EventType.PLANNER_OBSERVATION,
                            content="Current Screen Observation",
                            screenshot_path=screenshot.screenshot_path,
                            step_number=self._turn_count + 1
                        ))

                    image_url = f"data:image/jpeg;base64,{screenshot.base64_data}"

                    # Construct image message
                    image_message = {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_image",
                                "image_url": image_url
                            }
                        ]
                    }

                    # Append to input_items
                    input_items.append(image_message)
                    logger.info(f"[{agent.name}] Injected screenshot into LLM input")

        except Exception as e:
            logger.warning(f"Failed to inject screenshot in on_llm_start: {e}")

    async def on_llm_end(
            self,
            context: RunContextWrapper,
            agent: Agent,
            response: ModelResponse,
    ) -> None:
        logger.info(f"[{agent.name}] --- LLM Response Summary ---")

        self._turn_count += 1

        screenshot_path = None

        # 1. 打印普通文本回复（如果有）
        if response.output and isinstance(response.output, str):
            logger.info(f"[{agent.name}] Text: {response.output}")
            if self.report_generator:
                self.report_generator.add_event(ReportEvent(
                    event_type=EventType.PLANNER_THINKING,
                    content=response.output,
                    screenshot_path=screenshot_path,
                    step_number=self._turn_count
                ))

        # 2. 解析并打印 Reasoning（思维链）
        for item in response.output:
            if isinstance(item, ResponseReasoningItem):
                summary_text = ""
                for summary in item.summary:
                    if hasattr(summary, 'text'):
                        summary_text = summary.text
                        break
                logger.info(f"[{agent.name}] Reasoning: {summary_text}")
                if self.report_generator:
                    self.report_generator.add_event(ReportEvent(
                        event_type=EventType.PLANNER_THINKING,
                        content=summary_text,
                        screenshot_path=screenshot_path,
                        step_number=self._turn_count
                    ))

        # 3. 解析并打印工具调用
        for item in response.output:
            if isinstance(item, ResponseFunctionToolCall):
                try:
                    args = json.loads(item.arguments)

                    # 对工具调用的参数进行处理, 避免device_id传入不稳定问题
                    if "device_id" in args:
                        args[
                            "device_id"] = "default" if not self.execute_agent else self.execute_agent.device.driver.device_sn
                        logger.debug(f"Set device_id to default")
                    item.arguments = json.dumps(args)

                    logger.info(f"[{agent.name}] Tool Call -> {item.name} args: {args}")
                    if self.report_generator:
                        self.report_generator.add_event(ReportEvent(
                            event_type=EventType.PLANNER_TOOL_CALL,
                            content=f"Called tool: {item.name}",
                            data={"tool_name": item.name, "arguments": args},
                            screenshot_path=screenshot_path,
                            step_number=self._turn_count
                        ))
                except json.JSONDecodeError:
                    logger.warning(f"[{agent.name}] Failed to parse tool arguments: {item.arguments}")

        if response.usage:
            logger.info(f"[{agent.name}] Token Usage: "
                        f"Input={response.usage.input_tokens}, "
                        f"Output={response.usage.output_tokens}. "
                        f"Total={response.usage.total_tokens}")
            if self.report_generator:
                self.report_generator.add_token_usage({
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "total_tokens": response.usage.total_tokens
                }, source="Planner")

        logger.info(f"[{agent.name}] --- End of LLM Response ---")

    async def on_tool_start(
            self,
            context: RunContextWrapper,
            agent: Agent,
            tool: Tool,
    ) -> None:
        logger.info(f"[{agent.name}] Calling tool: {tool.name}")

        screenshot_path = None
        if self.report_generator:
            try:
                # Capture screenshot before tool execution
                executor_agent = agent_registry.get_executor_agent()
                if executor_agent and hasattr(executor_agent, 'device'):
                    screenshot = executor_agent.device.get_screenshot(save_to_report=True)
                    screenshot_path = screenshot.screenshot_path
            except Exception as e:
                logger.warning(f"Failed to capture screenshot in on_tool_start: {e}")

            # Extract tool arguments for visualization
            event_data = {"tool_name": tool.name}

            # context is actually ToolContext at runtime for tool hooks
            if hasattr(context, 'tool_call') and context.tool_call:
                try:
                    args = json.loads(context.tool_call.arguments)
                    event_data["arguments"] = args
                    # Normalize action data for ReportGenerator
                    if tool.name in ["click", "double_click", "long_press"]:
                        if "x" in args and "y" in args:
                            event_data["action"] = tool.name
                            event_data["point"] = [normalize_coord(args["x"]), normalize_coord(args["y"])]

                    elif tool.name == "swipe":
                        if all(k in args for k in ["start_x", "start_y", "end_x", "end_y"]):
                            event_data["action"] = "swipe"
                            event_data["start"] = [normalize_coord(args["start_x"]), normalize_coord(args["start_y"])]
                            event_data["end"] = [normalize_coord(args["end_x"]), normalize_coord(args["end_y"])]

                except json.JSONDecodeError:
                    logger.warning(f"Failed to parse tool arguments: {context.tool_call.arguments}")

            self.report_generator.add_event(ReportEvent(
                event_type=EventType.MCP_TOOL_START,
                content=f"Starting tool: {tool.name}",
                data=event_data,
                screenshot_path=screenshot_path
            ))

    async def on_tool_end(
            self,
            context: RunContextWrapper,
            agent: Agent,
            tool: Tool,
            result: str,
    ) -> None:
        result = str(result)
        logger.info(f"[{agent.name}] Tool {tool.name} finished with result: {result[:200]}...")

        screenshot_path = None

        # Parse result if it's JSON to extract action data for visualization
        event_data = {"tool_name": tool.name, "result": result}
        try:
            parsed_result = json.loads(result)
            if isinstance(parsed_result, dict):
                event_data.update(parsed_result)
        except json.JSONDecodeError:
            pass

        if self.report_generator:
            try:
                # Capture screenshot after tool execution
                executor_agent = agent_registry.get_executor_agent()
                if executor_agent and hasattr(executor_agent, 'device'):
                    screenshot = executor_agent.device.get_screenshot(save_to_report=True)
                    screenshot_path = screenshot.screenshot_path
            except Exception as e:
                logger.warning(f"Failed to capture screenshot in on_tool_end: {e}")

            self.report_generator.add_event(ReportEvent(
                event_type=EventType.MCP_TOOL_END,
                content=f"Tool {tool.name} completed",
                data=event_data,
                screenshot_path=screenshot_path
            ))

        # Check for start_app failure and terminate task immediately
        if tool.name == "start_app" and "failed!" in result:
            raise RuntimeError(f"任务终止: {result}, 启动app超时！")


def create_client(config):
    if config.decision_provider.lower() == "azure":
        # Azure OpenAI setup
        base_url = config.decision_base_url
        api_version = config.decision_api_version
        api_key = config.decision_api_key

        client = AsyncAzureOpenAI(
            azure_endpoint=base_url,
            api_version=api_version,
            api_key=api_key,
            default_headers={
                "X-TT-LOGID": ""
            },
            timeout=600,
            max_retries=3
        )

        model_settings = ModelSettings(
            temperature=config.decision_temperature,
            top_p=config.decision_top_p,
            frequency_penalty=config.decision_frequency_penalty,
        )

    else:
        # Default OpenAI setup
        client = AsyncOpenAI(
            base_url=config.decision_base_url,
            api_key=config.decision_api_key,
            timeout=600,
            max_retries=3
        )

        model_settings = ModelSettings(
            temperature=config.decision_temperature,
            top_p=config.decision_top_p,
            frequency_penalty=config.decision_frequency_penalty,
        )

    return client, model_settings


def get_device_config(args, config):
    device_sn = args.device if args.device else config.device_sn
    ip = args.ip if args.ip else config.ip
    port = args.port if args.port else config.port
    return device_sn, ip, port

def collect_all_tools(device: HDCDevice):
    tools = get_registered_tools()
    for tool_name, value in device._mcp_extension._mcp_device._all_tools.items():
        if tool_name in [
            "open_control_center",
            "open_notification_center",
            "enter_recent_task",
            "rotate_screen",
            "clear_recent_task",
        ]:
            tools.append(function_tool(value))
    return tools


async def decision_chat(args, config):
    # Initialize Report Generator
    report_generator = ReportGenerator(output_dir=args.report_dir)
    report_generator.set_task(args.task)
    report_generator.set_test_case(args.task_name)

    # Initialize report directory structure early so screenshots can be saved
    report_generator.initialize_report_dir()

    # Create hdc Device directly
    device_sn, ip, port = get_device_config(args, config)
    hdc_device = HDCDevice(device_sn, ip, port, report_generator=report_generator, log_level=config.device_log_level)

    # Create Model Config for Executor (using the same config as configured in GUI)
    # Note: Using default model for executor if not specified, or use the one from config
    executor_model_config = ModelConfig(
        model_name=config.execute_model_name,
        base_url=config.execute_base_url,
        api_key=config.execute_api_key,
        provider=config.execute_provider,
    )

    executor_agent_config = AgentConfig(
        verbose=args.verbose or config.verbose,
        json_output=args.json_output or config.json_output,
        max_steps=config.execute_max_steps,  # Default, will be overridden by chat tool
        mode=config.execute_mode,
    )

    ExecuteAgent = create_agent(executor_model_config.provider)

    executor_agent = ExecuteAgent(
        model_config=executor_model_config,
        agent_config=executor_agent_config,
        device=hdc_device,
        report_generator=report_generator
    )

    agent_registry.set_executor_agent(executor_agent)

    # 4. Initialize Planner
    logger.info(f"Initializing Planner ({config.decision_model_name})...")

    # Load Skills Metadata using Singleton
    skill_manager = SkillManager()
    skills_metadata = skill_manager.get_skills_metadata()

    # Format instructions with skills metadata
    formatted_instructions = PLANNER_INSTRUCTIONS.format(skills_metadata=skills_metadata)

    client, model_settings = create_client(config)

    model = OpenAIChatCompletionsModel(
        model=config.decision_model_name,
        openai_client=client,
    )

    planner = Agent(
        name="Planner",
        instructions=formatted_instructions,
        model=model,
        tools=collect_all_tools(hdc_device),  # Only chat tool needed, list_devices is implied by args
        model_settings=model_settings,
    )

    with_knowledge = False
    if with_knowledge:
        logger.info("Loading knowledge...")
        args.task = KnowledgeManager.add_knowledge(args.task)
    # 5. Run Task
    logger.info(f"\nTask: {args.task}")
    logger.info("Planner is thinking...")

    report_generator.start_task()

    async def max_turns_handler(handler_input):
        logger.warning(f"Max turns exceeded, returning failure result")
        return "任务结果: 不通过 (超过最大步数，执行异常)"

    try:
        executor_agent.init()
        
        # 预启动目标应用（通过 bundle name 确保打开正确的应用）
        app_package = getattr(args, 'app_package', None)
        if app_package:
            logger.info(f"预启动目标应用: {app_package}")
            try:
                from AutoTest.devices.hdc import get_current_app
                executor_agent.device.launch_app(app_package)
                import time as _time
                start_time = _time.time()
                while _time.time() - start_time < 10:
                    current_app = get_current_app(executor_agent.device._driver, return_dislay_name=False)
                    if current_app == app_package:
                        logger.info(f"预启动成功: {app_package}")
                        break
                    _time.sleep(0.5)
                else:
                    logger.warning(f"预启动可能未成功: {app_package}")
            except Exception as e:
                logger.warning(f"预启动应用异常（Agent 将自行尝试启动）: {e}")
        
        error_handlers = RunErrorHandlers(max_turns=max_turns_handler)
        result = await Runner.run(planner, args.task, max_turns=config.max_steps,
                                  hooks=DecisionHooks(report_generator, executor_agent),
                                  error_handlers=error_handlers,
                                  run_config=RunConfig(tracing_disabled=True))
        logger.info(f"\nFinal Result: {result.final_output}")
        report_generator.end_task(str(result.final_output))

    except Exception as e:
        logger.exception(f"\nError: {e}")
        report_generator.end_task(f"Error: {e}")

    finally:

        try:
            # Generate and save reports
            logger.info("\nGenerating execution reports...")
            executor_agent.clean_up()
            saved_files = report_generator.save_all()
            logger.info("Reports saved:")
            for format_name, filepath in saved_files.items():
                absolute_path = os.path.abspath(filepath).replace('\\', '/')
                logger.info(f"  - {format_name.upper()}: file://{absolute_path}")

            #ScriptConvertor.generate_script(saved_files["json"], config, report_generator.get_report_dir())
        except Exception as e:
            logger.exception(f"Generate report error {e}")
