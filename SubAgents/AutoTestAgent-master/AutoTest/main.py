import argparse
import asyncio
import io
import logging
import sys
import os
import traceback
setattr(sys, "log_mode", "no_console")

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "", "..")))

from AutoTest.config import config_manager
from AutoTest.logger import configure_logger, logger

default_task = \
"""
打开知乎 App。进入个人页，滑动到推荐问题，点击第一个问 题，点击下面的「写回答」。在回答发布器中输入正文内容「这是回答正文测试」。 点击工具栏中的「粗体」按钮，输入「粗体」文字。点击工具栏中的「引用」按 钮，输入「这是引用」文字。点击工具栏中的「分割线」按钮。点击工具栏中的 「有序列表，按钮，输入「这是第一个有序」文字。回车再输入「这是第二个有序 文字。点击工具栏中的「无序列表」按钮，输入「这是第一个无序」文字。回车再 输入「这是第二个无序」文字。点击工具栏中的「图片」按钮，选择一张本地图片 上传。点击工具栏中的「视频」按钮，选择一段本地视频上传。点击底部的+，然后 点击+里面的「添加链接」工具按钮，输入链接地址「https://www.zhihu.com」， 输入链接文本「这是百度」，然后点击弹窗中的确认按钮。回车。点击底部的+，然 后点击工具栏中的「@ 提到」按钮，滑动找到用户名旷「社区QA0021。等待视频上 传完成。点击「发布」按钮。
[知识库]
回车操作需要点击页面弹出键盘在操作
"""
# """
# 动作： 
# 1、进入设置-显示和亮度界面，调节亮度条 
# 2、打开控制中心，查看亮度条显示 
# 3、在控制中心中点击调节亮度条 
# 4、在设置-显示和亮度界面查看亮度条显示 
# 预期结果： 
# 2、控制中心与设置显示中调节的亮度条位置一致 
# 4、设置显示中亮度条与控制中心调节的位置一致
# """
# """
# 测试步骤: 
# 1. 启动抖音。 
# 2. 点击底部导航栏[我]选项，进入个人主页。 
# 3. 点击个人主页右上角的三道横线图标，打开侧边栏。 
# 4. 在侧边菜单栏中点击[观看历史]选项，进入视频观看历史列表页 
# 5. 点击列表内任意视频封面，进入观看历史内流页。 
# 6. 向上滑动页面，触发加载更多操作。 
# 预期结果: 观看历史内流页，可正常加载更多内容。 
# 知识库: 内流页: 点击视频封面后进入的视频播放页面
# """

async def main():
    parser = argparse.ArgumentParser(description="AutoTest Agent CLI")
    parser.add_argument("--device", default=None, help="Device serial number")
    parser.add_argument("--ip", default="127.0.0.1", help="Device ip")
    parser.add_argument("--port", default=8710, help="Device port")
    parser.add_argument("--task", help="Task description", default=None)
    parser.add_argument("--verbose", action="store_true", help="Enable verbose output")
    parser.add_argument("--json-output", action="store_true", help="Enable json output")
    parser.add_argument("--report-dir", default=None, help="Directory to save execution reports")
    parser.add_argument("--task-name", default=None, help="Test case name")
    parser.add_argument("--app-package", default=None, help="Target HarmonyOS bundle name")
    parser.add_argument("--config", default=None, help="Config file absolute path")
    parser.add_argument("--mode", default=None, help="Agent mode: 'layered' or 'single' (overrides config)")
    args = parser.parse_args()

    if args.report_dir:
        os.environ["HYPIUM_MCP_OUTPUT_DIR"] = args.report_dir
        log_file = os.path.join(args.report_dir, "agent.log")
    else:
        log_file = None
    
    configure_logger(console_level="DEBUG" if args.verbose else "INFO", log_file=log_file)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    config_manager.load_file_config(args.config)
    config = config_manager.get_effective_config()

    # 任务优先级：命令行参数 > config.local.yaml > 硬编码默认任务
    if args.task:
        task = args.task
    elif config.default_task:
        task = config.default_task
    else:
        task = default_task
    
    args.task = task

    if args.mode:
        config.agent_mode = args.mode

    if config.agent_mode == "single":
        if not config.unified_base_url or not config.unified_model_name:
            logger.error("Error: Unified model not configured for single mode. Please check config.yaml.")
            return 1
        from AutoTest.single_agent.agent import single_agent_chat
        await single_agent_chat(args, config)
    else:
        if not config.decision_base_url or not config.decision_model_name:
            logger.error("Error: Decision model not configured for layered mode. Please check config.yaml.")
            return 1
        from AutoTest.layered_agent_cli.decision import decision_chat
        await decision_chat(args, config)

    return 0


if __name__ == "__main__":
    os.environ["no_proxy"] = "10.85.177.21"
    os.environ["OPENAI_AGENTS_DISABLE_TRACING"] = "1"
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    exit_code = 0
    try:
        exit_code = loop.run_until_complete(main())
    except Exception:
        logger.exception("AutoTest execution failed")
        traceback.print_exc()
        exit_code = 1
    finally:
        logging.shutdown()
        loop.close()
        os._exit(exit_code)
