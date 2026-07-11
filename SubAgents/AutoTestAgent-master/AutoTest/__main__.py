import argparse
import asyncio
import logging
import os
import sys
import traceback

from AutoTest.config import config_manager
from AutoTest.logger import configure_logger, logger


async def main():
    parser = argparse.ArgumentParser(description="AutoTest Agent CLI")
    parser.add_argument("--device", default=None, help="Device serial number")
    parser.add_argument("--ip", default="127.0.0.1", help="Device ip")
    parser.add_argument("--port", default=8710, help="Device port")
    parser.add_argument("--task", required=True, help="Task description")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose output")
    parser.add_argument("--json-output", action="store_true", help="Enable json output")
    parser.add_argument("--report-dir", default=None, help="Directory to save execution reports")
    parser.add_argument("--task-name", default=None, help="Test case name")
    parser.add_argument("--app-package", default=None, help="Target app bundle name for pre-launching")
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
