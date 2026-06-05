import json
import asyncio
import time
import base64
import os

from openai import OpenAI, AsyncOpenAI, AsyncAzureOpenAI
from agents import function_tool
from hypium import UiDriver

from AutoTest.logger import logger
from AutoTest.config import config_manager

from .agent_registry import agent_registry
from .skill_manager import SkillManager
from ..devices.hdc import APP_PACKAGES, APP_ABILITIES
from ..reporter.reporter_types import EventType

# 在模块顶部创建一个注册表
TOOL_REGISTRY = {}
CHAT_LOCK = asyncio.Lock()

skill_manager = SkillManager()


def collect_function_tool(func):
    """
    收集并注册 function_tool 函数
    """
    # 先应用装饰器，得到装饰后的对象
    decorated_func = function_tool(func)
    # 将装饰后的函数存储到注册表
    TOOL_REGISTRY[func.__name__] = decorated_func
    return decorated_func


def get_registered_tools():
    """
    获取所有注册的工具函数列表
    """
    return list(TOOL_REGISTRY.values())


def get_driver() -> UiDriver:
    executor_agent = agent_registry.get_executor_agent()
    hdc_device = executor_agent.device
    return hdc_device.driver


@collect_function_tool
async def chat(message: str) -> str:
    """向执行模型发送子任务指令。
    Args:
        message(str):
            任务编号: [序号]
            目标描述: [具体的操作目标]
            执行条件: [前置条件或约束]
            预期结果: [操作完成后的状态]
            错误处理: [预期错误的处理方案]
    """
    async with CHAT_LOCK:

        logger.info(f"\n[Executor] Running: {message}")

        executor_agent = agent_registry.get_executor_agent()
        MCP_MAX_STEPS = executor_agent.agent_config.max_steps

        try:

            # 在同步方法中调用同步的 agent.run
            # 由于我们是在 executor 的独立上下文运行，这里直接调用
            # 注意：这里会阻塞 asyncio loop，但在 CLI 工具中是可以接受的
            # 或者使用 asyncio.to_thread 包装

            executor_agent.reset()
            result, steps = executor_agent.run(message), executor_agent.step_count

            logger.info(f"[Executor] Result ({steps} steps): {result}")

            # Filter out system prompts and images from history
            filtered_context = []
            for msg in executor_agent.context:
                if msg.get("role") == "system":
                    continue

                new_msg = msg.copy()
                content = msg.get("content")
                if isinstance(content, list):
                    # Filter out image content, keep text and other types
                    new_msg["content"] = [
                        item for item in content
                        if not isinstance(item, dict) or item.get("type") not in ["image_url", "image"]
                    ]

                filtered_context.append(new_msg)

            context_json = json.dumps(
                filtered_context, ensure_ascii=False, indent=2
            )

            if steps >= MCP_MAX_STEPS and result == "Max steps reached":
                return json.dumps({
                    "result": f"⚠️ 已达到最大步数限制（{MCP_MAX_STEPS}步）。执行模型可能遇到了困难，任务未完成。"
                              f"\n\n请查看执行历史\n\n建议: 请重新规划任务或将其拆分为更小的子任务",
                    "steps": MCP_MAX_STEPS,
                    "success": False,
                    "history": context_json
                }, ensure_ascii=False)

            return json.dumps({
                "result": result,
                "steps": steps,
                "success": True,
                "history": context_json
            }, ensure_ascii=False)

        except Exception as e:
            logger.info(f"[Executor] Error: {e}")
            return json.dumps({"result": str(e), "success": False}, ensure_ascii=False)


# @collect_function_tool
async def get_package_name() -> dict[str, str]:
    """获取所有支持的包名"""
    return APP_PACKAGES


def get_main_ablity(bundle_name: str) -> str:
    """获取应用的主要能力"""
    from .ability_helper import get_main_ability
    result = APP_ABILITIES.get(bundle_name)
    if result is None:
        result = get_main_ability(get_driver(), bundle_name)
    else:
        return result
    if not result:
        logger.info(f"Fail to get main ability for bundle {bundle_name}, using default: EntryAbility")
        result = "EntryAbility"
    else:
        result = result.get("name", "EntryAbility")
    return result


def _start_app(app_name: str) -> str:
    bundle_name = APP_PACKAGES.get(app_name, app_name)
    ability = get_main_ablity(bundle_name)
    driver = get_driver()
    start_time = time.time()
    driver.start_app(bundle_name, ability)
    from AutoTest.devices.hdc import get_current_app
    while time.time() - start_time < 10:
        current_app_name = get_current_app(driver, return_dislay_name=False)
        if current_app_name == bundle_name:
            return "start {} successfully".format(app_name)
        driver.wait(0.5)
    return "start {} failed!".format(app_name)


@collect_function_tool
async def start_app(app_name: str) -> str:
    """

    Args:
        app_name: 启动对应名称的app，必须是完整的应用中文名称或者应用包名

    Returns:

    """
    return await asyncio.to_thread(_start_app, app_name)


def _stop_app(app_name: str) -> str:
    bundle_name = APP_PACKAGES.get(app_name, app_name)
    driver = get_driver()
    driver.stop_app(bundle_name)
    return "stop {} successfully. Task Finished. Please output the final result now.".format(app_name)


@collect_function_tool
async def stop_app(app_name: str) -> str:
    """杀掉对应名称的app"""
    return await asyncio.to_thread(_stop_app, app_name)


def _clear_app(app_name: str) -> str:
    bundle_name = APP_PACKAGES.get(app_name, app_name)
    driver = get_driver()
    driver.clear_app_data(bundle_name)
    return "clear {} successfully".format(app_name)


@collect_function_tool
async def clear_app(app_name: str) -> str:
    """清除对应应用的数据，用于模拟应用首次安装的情况"""
    return await asyncio.to_thread(_clear_app, app_name)


def _go_back() -> str:
    driver = get_driver()
    driver.press_back()
    return "go back successfully"


@collect_function_tool
async def go_back() -> str:
    """单次返回"""
    return await asyncio.to_thread(_go_back)


def _go_back_twice() -> str:
    driver = get_driver()
    driver.press_back()
    driver.wait(1)
    driver.press_back()
    return "go back twice successfully"


@collect_function_tool
async def go_back_twice() -> str:
    """连续两次返回"""
    return await asyncio.to_thread(_go_back_twice)


@collect_function_tool
async def wait(times: int) -> str:
    """等待几秒，用于等待应用加载或者其他事情"""
    await asyncio.sleep(times)
    return json.dumps({
        "action": "wait",
        "seconds": times,
        "message": "wait {} seconds successfully".format(times)
    })


def _go_home() -> str:
    driver = get_driver()
    driver.press_home()
    return "go home successfully"


@collect_function_tool
async def go_home() -> str:
    """回到桌面"""
    return await asyncio.to_thread(_go_home)


@collect_function_tool
async def login() -> str:
    """登录抖音"""
    return json.dumps({
        "action": "login",
        "message": "login successfully"
    })


@collect_function_tool
async def load_skill(skill_name: str) -> str:
    """
    加载指定技能的详细步骤。
    当你想使用某个技能时，请先调用此工具获取技能的具体操作步骤。
    """
    content = skill_manager.get_skill_content(skill_name)
    if content:
        return f"技能 '{skill_name}' 加载成功。内容如下：\n\n{content}"
    else:
        return f"未找到技能 '{skill_name}'。请检查技能名称是否正确。"


async def verify(verification_description: str) -> str:
    """
    基于最近的执行记录（图片和描述）验证任务执行结果。
    
    Args:
        verification_description: 需要验证的内容描述（例如：“检查是否成功登录”，“确认订单金额是否为25.5元”）。
        
    Returns:
        验证结果，包含通过与否及详细说明。
    """
    executor_agent = agent_registry.get_executor_agent()

    # 尝试获取 ReportGenerator
    report_generator = getattr(executor_agent, "_report_generator", None)
    if not report_generator:
        # 尝试公开属性
        report_generator = getattr(executor_agent, "report_generator", None)

    if not report_generator:
        return json.dumps({
            "verified": False,
            "reason": "Report generator not available, cannot retrieve execution history."
        }, ensure_ascii=False)

    # 获取最近的10个包含截图的事件
    events_with_screenshots = []
    # 倒序遍历事件列表
    for event in reversed(report_generator.events):
        # 跳过 PLANNER_OBSERVATION 类型的事件，避免重复输入（因为该事件通常只是记录 Planner 看到的初始截图）
        if event.event_type.value == EventType.PLANNER_OBSERVATION:
            continue

        if event.screenshot_path and os.path.exists(event.screenshot_path):
            events_with_screenshots.append(event)
        if len(events_with_screenshots) >= 10:
            break

    if not events_with_screenshots:
        return json.dumps({
            "verified": False,
            "reason": "No screenshots found in execution history."
        }, ensure_ascii=False)

    # 构建 LLM 输入
    messages = [
        {
            "role": "system",
            "content": (
                "你是一个自动化测试验证专家。请根据提供的最近执行步骤（截图和日志）"
                "验证是否满足用户的验证要求。请仔细观察截图中的UI状态、文字信息等。"
                "输出格式要求：请返回JSON格式，包含 'verified' (boolean) 和 'reason' (string) 两个字段。"
            )
        }
    ]

    content_list = [{"type": "text", "text": f"验证要求: {verification_description}\n\n最近执行历史 (按时间顺序):"}]

    # 将事件按时间正序排列
    for event in reversed(events_with_screenshots):
        # 读取并编码图片
        try:
            with open(event.screenshot_path, "rb") as image_file:
                base64_image = base64.b64encode(image_file.read()).decode('utf-8')

            content_list.append({
                "type": "text",
                "text": f"时间: {event.timestamp.strftime('%H:%M:%S')}\n事件类型: {event.event_type.value}\n内容: {event.content}"
            })
            content_list.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/jpeg;base64,{base64_image}"
                }
            })
        except Exception as e:
            logger.warning(f"Failed to read screenshot {event.screenshot_path}: {e}")
            continue

    messages.append({"role": "user", "content": content_list})

    # 获取配置
    config = config_manager.get_effective_config()

    # 确定模型参数
    # 优先使用 verify_model 配置，如果未配置模型名称，则回退到 decision_model
    if config.verify_model_name:
        provider = config.verify_provider
        base_url = config.verify_base_url
        api_key = config.verify_api_key
        api_version = config.verify_api_version
        model_name = config.verify_model_name
        temperature = config.verify_temperature
        top_p = config.verify_top_p
        frequency_penalty = config.verify_frequency_penalty
    else:
        provider = config.decision_provider
        base_url = config.decision_base_url
        api_key = config.decision_api_key
        api_version = config.decision_api_version
        model_name = config.decision_model_name
        temperature = config.decision_temperature
        top_p = config.decision_top_p
        frequency_penalty = config.decision_frequency_penalty

    try:
        if provider.lower() == "azure":
            client = AsyncAzureOpenAI(
                azure_endpoint=base_url,
                api_version=api_version,
                api_key=api_key,
                timeout=600,
                max_retries=3
            )
        else:
            client = AsyncOpenAI(
                base_url=base_url,
                api_key=api_key,
                timeout=600,
                max_retries=3
            )

        response = await client.chat.completions.create(
            model=model_name,
            messages=messages,
            temperature=temperature,
            top_p=top_p,
            frequency_penalty=frequency_penalty,
            response_format={"type": "json_object"}
        )

        # 记录 Token 使用情况
        if response.usage:
            logger.info(f"[Verify] Token Usage: Input={response.usage.prompt_tokens}, "
                        f"Output={response.usage.completion_tokens}, "
                        f"Total={response.usage.total_tokens}")
            if report_generator:
                report_generator.add_token_usage({
                    "input_tokens": response.usage.prompt_tokens,
                    "output_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens
                }, source="Verify")

        result_json_str = response.choices[0].message.content
        logger.info(f"Verify result: {result_json_str}")

        # 尝试解析 JSON 结果
        result_data = json.loads(result_json_str)
        return json.dumps(result_data, ensure_ascii=False)

    except Exception as e:
        logger.error(f"LLM verification failed: {e}")
        return json.dumps({
            "verified": False,
            "reason": f"Verification process failed: {str(e)}"
        }, ensure_ascii=False)
