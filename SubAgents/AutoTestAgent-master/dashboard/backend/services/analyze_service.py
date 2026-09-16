"""
分析服务

提供两种分析能力：
- 用例分析（analyze_case_stream）：分析单条执行报告，结果缓存在 report_dir/analysis/
- 任务分析（analyze_task_stream）：基于用例分析结果生成任务级汇总，结果缓存在 task_dir/analysis/
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Optional
from logger import logger
from utils.report_utils import _strip_bom
from AutoTest.common.config import config_manager
from AutoTest.common.model_factory import create_client_from_dict
from services.report_service import ReportService
from services.prompt_service import PromptService

STREAM_CHUNK_SIZE = 50
ANALYSIS_SUBDIR = "analysis"
MAX_LOG_LENGTH = 20000


class AnalyzeService:

    def __init__(self, tasks_store: dict, prompt_service: PromptService):
        self.tasks_store = tasks_store
        self.report_service = ReportService()
        self.prompt_service = prompt_service

    @staticmethod
    def _read_analysis(analysis_dir: Path, filename: str) -> Optional[str]:
        cache_file = analysis_dir / ANALYSIS_SUBDIR / filename
        if not cache_file.exists():
            return None
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                result = data.get("result", "")
                if result:
                    logger.info(f"分析缓存命中: {cache_file}")
                    return result
        except Exception as e:
            logger.warning(f"读取分析缓存失败: {e}")
        return None

    @staticmethod
    def _save_analysis(analysis_dir: Path, filename: str, result: str):
        cache_dir = analysis_dir / ANALYSIS_SUBDIR
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / filename
        try:
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump({
                    "result": result,
                    "created_at": datetime.now().isoformat(),
                }, f, ensure_ascii=False, indent=2)
            logger.info(f"分析缓存已保存: {cache_file}")
        except Exception as e:
            logger.warning(f"保存分析缓存失败: {e}")

    @staticmethod
    def _stream_cached_text(text: str):
        for i in range(0, len(text), STREAM_CHUNK_SIZE):
            chunk = text[i:i + STREAM_CHUNK_SIZE]
            yield f"data: {json.dumps({'type': 'text', 'content': chunk}, ensure_ascii=False)}\n\n"

    def _create_client(self, config):
        client, _ = create_client_from_dict({
            "name": config.decision_model_name,
            "base_url": config.decision_base_url,
            "api_key": config.decision_api_key,
            "api_version": config.decision_api_version,
            "temperature": config.decision_temperature,
            "top_p": config.decision_top_p,
            "frequency_penalty": config.decision_frequency_penalty,
            "max_token": config.decision_max_token,
        })
        return client

    def _load_report_json(self, report_dir: Path) -> Optional[dict]:
        if not report_dir or not report_dir.exists():
            return None

        json_files = sorted(
            report_dir.rglob("*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        report_json = [
            f for f in json_files
            if f.parent.name != "layout" and f.parent.name != ANALYSIS_SUBDIR
        ]

        if report_json:
            try:
                with open(report_json[0], "r", encoding="utf-8") as f:
                    content = f.read()
                    content = _strip_bom(content)
                    return json.loads(content)
            except Exception as e:
                logger.warning(f"加载 report.json 失败: {e}")

        log_files = list(report_dir.rglob("agent.log"))
        if log_files:
            best_log = max(log_files, key=lambda f: f.stat().st_size)
            if best_log.stat().st_size == 0:
                others = [f for f in log_files if f != best_log and f.stat().st_size > 0]
                best_log = others[0] if others else None
            if best_log:
                try:
                    return self.report_service.parse_agent_log(best_log, "")
                except Exception as e:
                    logger.warning(f"解析 agent.log 失败: {e}")

        return None

    @staticmethod
    def _build_execution_log(events: list) -> str:
        log_lines = []
        for i, ev in enumerate(events):
            evt_type = ev.get("event_type", "")
            content = ev.get("content", "")
            data = ev.get("data", {}) or {}

            if evt_type == "planner_thinking":
                log_lines.append(f"[{i+1}] 思考: {content}")
            elif evt_type == "planner_tool_call":
                tool = data.get("tool_name", "")
                args = data.get("arguments", "")
                log_lines.append(f"[{i+1}] 调用工具 {tool}({args})")
            elif evt_type == "mcp_tool_end":
                tool = data.get("tool_name", "")
                result = data.get("result", "")
                log_lines.append(f"[{i+1}] 执行完成 {tool}: {result}")
            elif evt_type == "planner_observation":
                log_lines.append(f"[{i+1}] 观察屏幕")
            elif evt_type == "task_start":
                log_lines.append(f"[{i+1}] 任务开始: {content}")
            elif evt_type == "task_end":
                log_lines.append(f"[{i+1}] 任务结束: {content}")

        return "\n".join(log_lines)

    def _load_multi_case_data(self, task_data: dict) -> Optional[list[dict]]:
        cases = task_data.get("cases")
        if not cases:
            return None

        result = []
        for i, case in enumerate(cases):
            status = case.get("status")
            if not status or status == "UNKNOWN":
                continue

            case_info = {
                "exec_index": case.get("exec_index", i + 1),
                "case_name": case.get("case_name", ""),
                "status": status,
                "duration_seconds": case.get("duration_seconds", 0),
                "reason": case.get("reason", ""),
                "report_dir": case.get("report_dir", ""),
                "test_steps": case.get("test_steps", ""),
            }

            report_dir = case_info["report_dir"]
            if report_dir:
                report_data = self._load_report_json(Path(report_dir))
                if report_data:
                    events = report_data.get("events", [])
                    case_info["execution_log"] = self._build_execution_log(events)
                else:
                    case_info["execution_log"] = ""
            else:
                case_info["execution_log"] = ""

            result.append(case_info)

        return result if result else None

    @staticmethod
    def _build_analysis_prompt(
        task_name: str,
        task_desc: str,
        task_status: str,
        task_result: str,
        test_case: str,
        agent_prompt: Optional[str],
        execution_log: str,
    ) -> str:
        return f"""分析自动化测试执行日志，评估执行质量。

## 任务信息
- 任务名称: {task_name or '(未命名)'}
- 任务描述: {task_desc or '(未指定)'}
- 任务状态: {task_status or '(未知)'}
- 任务结果: {task_result or '(无)'}

## 测试用例
{test_case or task_desc or '(未指定)'}

## 执行日志
{execution_log or '(无执行日志)'}

请用 Markdown 格式总结：执行是否成功、主要步骤回顾、发现的问题、改进建议。"""

    async def _stream_llm(self, client, config, user_message: str, system_message: Optional[str] = ""):
        messages = []
        if system_message:
            messages.append({"role": "system", "content": system_message})
        messages.append({"role": "user", "content": user_message})

        stream = await client.chat.completions.create(
            model=config.decision_model_name,
            messages=messages,
            temperature=config.decision_temperature,
            max_tokens=4096,
            stream=True,
        )

        full_text = []
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                delta = chunk.choices[0].delta.content
                full_text.append(delta)
                yield delta

    async def _get_case_analysis(
        self, report_dir: Path, report_data: dict, agent_prompt: Optional[str], client, config
    ) -> str:
        cached = self._read_analysis(report_dir, "case_analysis.json")
        if cached:
            return cached

        events = report_data.get("events", [])
        task = report_data.get("task", "")
        test_case = report_data.get("test_case", "")

        execution_log = self._build_execution_log(events)
        if len(execution_log) > MAX_LOG_LENGTH:
            execution_log = execution_log[:MAX_LOG_LENGTH] + "\n...(日志过长，已截断)"

        user_message = self._build_analysis_prompt(
            task_name=task,
            task_desc=test_case or task,
            task_status="",
            task_result="",
            test_case=test_case,
            agent_prompt=agent_prompt,
            execution_log=execution_log,
        )

        full_text = []
        async for delta in self._stream_llm(client, config, user_message, agent_prompt):
            full_text.append(delta)

        result = "".join(full_text)
        self._save_analysis(report_dir, "case_analysis.json", result)
        return result

    async def analyze_case_stream(
        self, report_data: dict, report_dir: str = ""
    ):
        """用例分析：分析单条执行报告，结果缓存在 report_dir/analysis/case_analysis.json"""
        logger.info("开始用例分析")

        config_manager.load_file_config()
        config = config_manager.get_effective_config()

        if not config.decision_model_name or not config.decision_api_key:
            yield f"data: {json.dumps({'type': 'error', 'content': '未配置模型'}, ensure_ascii=False)}\n\n"
            return

        report_path = Path(report_dir) if report_dir else None

        if report_path:
            cached = self._read_analysis(report_path, "case_analysis.json")
            if cached:
                yield f"data: {json.dumps({'type': 'progress', 'content': '使用缓存结果...'}, ensure_ascii=False)}\n\n"
                for chunk in self._stream_cached_text(cached):
                    yield chunk
                yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"
                logger.info("用例分析完成（缓存）")
                return

        client = self._create_client(config)
        agent_prompt = self.prompt_service.get_default_content("case")
        if not agent_prompt:
            logger.warning("用例分析失败：未配置默认提示词")
            yield f"data: {json.dumps({'type': 'error', 'content': '未配置用例分析的默认提示词，请前往「Prompt管理」页面新建并设为默认'}, ensure_ascii=False)}\n\n"
            return
        logger.info(f"用例分析提示词: id=已获取, length={len(agent_prompt)}")

        yield f"data: {json.dumps({'type': 'progress', 'content': '正在调用 AI 分析...'}, ensure_ascii=False)}\n\n"

        try:
            events = report_data.get("events", [])
            task = report_data.get("task", "")
            test_case = report_data.get("test_case", "")

            execution_log = self._build_execution_log(events)
            if len(execution_log) > MAX_LOG_LENGTH:
                execution_log = execution_log[:MAX_LOG_LENGTH] + "\n...(日志过长，已截断)"

            user_message = self._build_analysis_prompt(
                task_name=task,
                task_desc=test_case or task,
                task_status="",
                task_result="",
                test_case=test_case,
                agent_prompt=agent_prompt,
                execution_log=execution_log,
            )

            full_text = []
            async for delta in self._stream_llm(client, config, user_message, agent_prompt):
                full_text.append(delta)
                yield f"data: {json.dumps({'type': 'text', 'content': delta}, ensure_ascii=False)}\n\n"

            result = "".join(full_text)
            if report_path:
                self._save_analysis(report_path, "case_analysis.json", result)

            yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"
            logger.info("用例分析完成")

        except Exception as e:
            logger.exception(f"用例分析失败: {e}")
            yield f"data: {json.dumps({'type': 'error', 'content': f'分析失败: {e}'}, ensure_ascii=False)}\n\n"

    async def analyze_task_stream(self, task_id: str):
        """任务分析：基于用例分析结果生成任务级汇总，结果缓存在 task_dir/analysis/task_analysis.json"""
        logger.info(f"开始任务分析：{task_id}")

        config_manager.load_file_config()
        config = config_manager.get_effective_config()

        if not config.decision_model_name or not config.decision_api_key:
            yield f"data: {json.dumps({'type': 'error', 'content': '未配置模型'}, ensure_ascii=False)}\n\n"
            return

        task_data = self.tasks_store.get(task_id)
        if not task_data:
            yield f"data: {json.dumps({'type': 'error', 'content': f'未找到任务 {task_id}'}, ensure_ascii=False)}\n\n"
            return

        task_dir = task_data.get("task_dir", "")
        if not task_dir:
            yield f"data: {json.dumps({'type': 'error', 'content': '任务目录不存在'}, ensure_ascii=False)}\n\n"
            return

        cache_dir = Path(task_dir)

        cached = self._read_analysis(cache_dir, "task_analysis.json")
        if cached:
            yield f"data: {json.dumps({'type': 'progress', 'content': '使用缓存结果...'}, ensure_ascii=False)}\n\n"
            for chunk in self._stream_cached_text(cached):
                yield chunk
            yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"
            logger.info(f"任务 {task_id} 分析完成（缓存）")
            return

        yield f"data: {json.dumps({'type': 'progress', 'content': '正在加载报告数据...'}, ensure_ascii=False)}\n\n"

        agent_prompt = self.prompt_service.get_default_content("task")
        if not agent_prompt:
            logger.warning(f"任务分析失败：未配置默认提示词, task_id={task_id}")
            yield f"data: {json.dumps({'type': 'error', 'content': '未配置任务分析的默认提示词，请前往「Prompt管理」页面新建并设为默认'}, ensure_ascii=False)}\n\n"
            return
        logger.info(f"任务分析提示词: task_id={task_id}, length={len(agent_prompt)}")
        task_name = task_data.get("task_name", "")
        task_desc = task_data.get("task", "")
        task_status = task_data.get("status", "")
        task_result = task_data.get("result", "")

        try:
            client = self._create_client(config)

            case_analyses = []

            cases = self._load_multi_case_data(task_data)
            if not cases:
                yield f"data: {json.dumps({'type': 'error', 'content': '无可用的用例数据'}, ensure_ascii=False)}\n\n"
                return

            total = len(cases)
            for i, c in enumerate(cases):
                report_dir = c.get("report_dir", "")
                if not report_dir:
                    continue

                case_name = c["case_name"]
                yield f"data: {json.dumps({'type': 'progress', 'content': f'用例分析进度: {i+1}/{total} - {case_name}'}, ensure_ascii=False)}\n\n"

                report_path = Path(report_dir)
                report_data = self._load_report_json(report_path)
                if not report_data:
                    continue

                analysis = await self._get_case_analysis(
                    report_path, report_data, agent_prompt, client, config
                )
                case_analyses.append({
                    "exec_index": c["exec_index"],
                    "case_name": c["case_name"],
                    "status": c["status"],
                    "analysis": analysis,
                })

            if not case_analyses:
                yield f"data: {json.dumps({'type': 'error', 'content': '无可用的用例分析结果'}, ensure_ascii=False)}\n\n"
                return

            yield f"data: {json.dumps({'type': 'progress', 'content': f'共 {len(case_analyses)} 个用例分析完成，正在生成任务汇总...'}, ensure_ascii=False)}\n\n"

            passed = sum(1 for c in case_analyses if c["status"] == "PASS")
            failed = sum(1 for c in case_analyses if c["status"] == "FAIL")
            total = len(case_analyses)
            unknown = total - passed - failed

            summary_lines = [
                "| 序号 | 用例名 | 状态 | 分析结果 |",
                "|------|--------|------|----------|",
            ]
            for ca in case_analyses:
                brief = ca["analysis"].replace("\n", " ")[:200]
                summary_lines.append(
                    f"| {ca['exec_index']} | {ca['case_name']} | {ca['status']} | {brief} |"
                )
            summary_table = "\n".join(summary_lines)

            detail_lines = []
            for ca in case_analyses:
                detail_lines.append(
                    f"### [{ca['exec_index']}] {ca['case_name']} ({ca['status']})\n{ca['analysis']}"
                )
            detail_text = "\n\n".join(detail_lines)
            if len(detail_text) > 15000:
                detail_text = detail_text[:15000] + "\n...(内容过长，已截断)"

            user_message = f"""基于以下用例分析结果，生成任务级汇总报告。

## 任务信息
- 任务名称: {task_name or '(未命名)'}
- 任务描述: {task_desc or '(未指定)'}
- 任务状态: {task_status or '(未知)'}
- 任务结果: {task_result or '(无)'}
- 总用例数: {total}，通过: {passed}，失败: {failed}，未知: {unknown}
- 通过率: {f"{passed/total*100:.1f}%" if total > 0 else "N/A"}

## 各用例分析汇总
{summary_table}

## 各用例详细分析
{detail_text}

请用 Markdown 格式输出汇总报告，包括：
1. **整体概况**：通过率、执行效率
2. **失败分析**：失败用例的共性问题和根因
3. **通过用例**：简要总结通过用例的执行质量
4. **改进建议**：针对发现的问题提出具体改进方案"""

            full_text = []
            async for delta in self._stream_llm(client, config, user_message, agent_prompt):
                full_text.append(delta)
                yield f"data: {json.dumps({'type': 'text', 'content': delta}, ensure_ascii=False)}\n\n"

            result = "".join(full_text)
            self._save_analysis(cache_dir, "task_analysis.json", result)

            yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"
            logger.info(f"任务 {task_id} 分析完成")

        except Exception as e:
            logger.exception(f"任务分析失败: {e}")
            yield f"data: {json.dumps({'type': 'error', 'content': f'分析失败: {e}'}, ensure_ascii=False)}\n\n"
