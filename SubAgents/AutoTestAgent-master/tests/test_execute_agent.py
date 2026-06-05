import asyncio
import sys
sys.path.append(r"D:\workspace\auto_test_agent\auto_test")
from AutoTest.config import config_manager, AgentConfig
from AutoTest.config import ModelConfig
from AutoTest.devices.hdc_device import HDCDevice
from AutoTest.execute_agents.mai_ui.agent import MaiUiAgent
from AutoTest.logger import configure_logger
from AutoTest.reporter import ReportGenerator

config_manager.load_file_config()
config = config_manager.get_effective_config()

executor_model_config = ModelConfig(
    model_name=config.execute_model_name,
    base_url=config.execute_base_url,
    api_key=config.execute_api_key,
    provider=config.execute_provider,
    temperature=0
)

executor_agent_config = AgentConfig(
    verbose=True,
    max_steps=config.execute_max_steps,  # Default, will be overridden by chat tool
    mode=config.execute_mode,
)

reporter = ReportGenerator(output_dir="")
hdc_device = HDCDevice("3TM0124724000317", report_generator=reporter)


def output_think(msg):
    print(msg, end="")


executor_agent = MaiUiAgent(
    model_config=executor_model_config,
    agent_config=executor_agent_config,
    device=hdc_device,
    thinking_callback=output_think
)

configure_logger(console_level="INFO")


# async def run_task(task):
#     try:
#
#     finally:
#         pass


# asyncio.run(run_task("发送一条短信给10086, 内容为你好世界(短信包名为com.ohos.mms)"))

# asyncio.run(run_task("进入应用市场，下载以下应用: 百度，百度地图，百度文库，百度网盘，百度贴吧，百度输入法，百词斩，移动爱家，航旅纵横，菜鸟，豆瓣"))

# executor_agent.run("点击短信，创建一条短信给10086, 内容是你好哦，不要发送(10086会自动替换为中国移动通信，无需修正)")
executor_agent.run("点击畅联通信")
executor_agent.clean_up()

# asyncio.run(run_task("点击头像->点击日常办公->点击职场人->点击完成设置->点击提取文字"))
