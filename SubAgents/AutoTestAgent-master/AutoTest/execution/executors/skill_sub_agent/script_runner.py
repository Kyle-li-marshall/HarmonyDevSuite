"""技能脚本执行：进程内优先，回退子进程。

SkillSubAgent 专属能力，供 ``run_skill_script`` 调用。Python 脚本若声明
``run(context)`` / ``main(context)`` 入口，则在当前进程内执行并注入 device/driver
等运行时上下文；否则回退到 bash/python3/node 子进程执行。
"""

import ast
import asyncio
from contextlib import redirect_stderr, redirect_stdout, suppress
import importlib.util
from io import StringIO
import json
import os
import re
import shlex
import subprocess
import sys
import time
import traceback
from types import SimpleNamespace
from typing import Any

from AutoTest.common.logger import logger
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.tools.mcp_tools.registry import skill_manager


def _run_shell_command_sync(
    command: str,
    cwd: str | None = None,
    timeout: int = 120,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """同步执行 shell 命令并返回结构化结果。"""
    shell_env = dict(os.environ)
    if env:
        shell_env.update(env)

    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=shell_env,
        )
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        combined = stdout + stderr if stderr else stdout

        return {
            "success": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "output": combined[-8000:] if len(combined) > 8000 else combined,
            "truncated": len(combined) > 8000,
            "command": command,
            "cwd": cwd or os.getcwd(),
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "returncode": -1,
            "stdout": "",
            "stderr": "",
            "output": f"Command timed out after {timeout} seconds",
            "truncated": False,
            "command": command,
            "cwd": cwd or os.getcwd(),
            "timeout": True,
        }
    except Exception as e:
        return {
            "success": False,
            "returncode": -1,
            "stdout": "",
            "stderr": str(e),
            "output": f"Error executing command: {e}",
            "truncated": False,
            "command": command,
            "cwd": cwd or os.getcwd(),
        }


def _build_skill_script_context(
    skill_name: str,
    script_name: str,
    script_path: str,
    skill_dir: str | None,
    args: str,
    base_cwd: str | None = None,
) -> SimpleNamespace:
    """构建注入到进程内技能脚本的运行时上下文。"""
    executor_agent = agent_registry.get_executor_agent()
    device = getattr(executor_agent, "device", None)
    driver = getattr(device, "driver", None) if device else None
    hypium_device = getattr(driver, "_device", None) if driver else None
    report_generator = (
        getattr(executor_agent, "_report_generator", None)
        or getattr(executor_agent, "report_generator", None)
        or getattr(device, "_report_generator", None)
        or getattr(device, "report_generator", None)
    )
    report_dir = getattr(report_generator, "report_dir", None) if report_generator else None
    if report_dir is not None:
        report_dir = os.fspath(report_dir)
        if not os.path.isabs(report_dir) and base_cwd:
            report_dir = os.path.join(base_cwd, report_dir)
        report_dir = os.path.abspath(report_dir)

    return SimpleNamespace(
        skill_name=skill_name,
        script_name=script_name,
        script_path=script_path,
        skill_dir=skill_dir,
        args=args,
        argv=shlex.split(args) if args else [],
        executor_agent=executor_agent,
        device=device,
        driver=driver,
        hypium_device=hypium_device,
        report_dir=report_dir,
    )


def _json_safe(value: Any) -> Any:
    """返回 JSON 可序列化的值，否则返回其 repr。"""
    try:
        json.dumps(value, ensure_ascii=False)
        return value
    except TypeError:
        return repr(value)


def _python_skill_has_in_process_entrypoint(script_path: str) -> bool:
    """判断 Python 技能脚本是否声明了 run(context)/main(context)。"""
    try:
        with open(script_path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=script_path)
    except Exception as e:
        logger.warning(f"[SkillScript] Failed to parse Python script {script_path}: {e}")
        return False

    return any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in ("run", "main")
        and (node.args.args or node.args.posonlyargs)
        for node in tree.body
    )


def _run_python_skill_script_in_process_sync(
    skill_name: str,
    script_name: str,
    script_path: str,
    skill_dir: str | None,
    args: str,
) -> dict[str, Any]:
    """若 Python 技能脚本暴露 run/main，则在当前进程内执行。"""
    stdout = StringIO()
    stderr = StringIO()
    old_cwd = os.getcwd()
    added_sys_path = False
    module_name = f"_skill_script_{re.sub(r'[^0-9a-zA-Z_]', '_', skill_name)}_{int(time.time() * 1000)}"

    try:
        if skill_dir:
            os.chdir(skill_dir)
            if skill_dir not in sys.path:
                sys.path.insert(0, skill_dir)
                added_sys_path = True

        spec = importlib.util.spec_from_file_location(module_name, script_path)
        if not spec or not spec.loader:
            return {
                "success": False,
                "returncode": -1,
                "stdout": "",
                "stderr": "",
                "output": f"Unable to load Python script: {script_path}",
                "truncated": False,
                "script_path": script_path,
                "cwd": skill_dir or old_cwd,
                "in_process": True,
            }

        module = importlib.util.module_from_spec(spec)
        with redirect_stdout(stdout), redirect_stderr(stderr):
            spec.loader.exec_module(module)

            entry = getattr(module, "run", None) or getattr(module, "main", None)
            if not callable(entry):
                return {
                    "success": False,
                    "fallback_to_subprocess": True,
                    "returncode": -1,
                    "stdout": stdout.getvalue(),
                    "stderr": stderr.getvalue(),
                    "output": "Python script has no callable run(context) or main(context) entrypoint",
                    "truncated": False,
                    "script_path": script_path,
                    "cwd": skill_dir or old_cwd,
                    "in_process": True,
                }

            context = _build_skill_script_context(skill_name, script_name, script_path, skill_dir, args, old_cwd)
            result = entry(context)
            if asyncio.iscoroutine(result):
                result = asyncio.run(result)

        stdout_value = stdout.getvalue()
        stderr_value = stderr.getvalue()
        output_parts = []
        if stdout_value:
            output_parts.append(stdout_value)
        if stderr_value:
            output_parts.append(stderr_value)
        if result is not None:
            output_parts.append(
                result if isinstance(result, str) else json.dumps(_json_safe(result), ensure_ascii=False)
            )
        combined = "".join(output_parts)

        return {
            "success": True,
            "returncode": 0,
            "stdout": stdout_value,
            "stderr": stderr_value,
            "result": _json_safe(result),
            "output": combined[-8000:] if len(combined) > 8000 else combined,
            "truncated": len(combined) > 8000,
            "script_path": script_path,
            "cwd": skill_dir or old_cwd,
            "in_process": True,
        }
    except Exception as e:
        stdout_value = stdout.getvalue()
        stderr_value = stderr.getvalue()
        error = traceback.format_exc()
        combined = stdout_value + stderr_value + error
        return {
            "success": False,
            "returncode": -1,
            "stdout": stdout_value,
            "stderr": stderr_value + error,
            "error": repr(e),
            "output": combined[-8000:] if len(combined) > 8000 else combined,
            "truncated": len(combined) > 8000,
            "script_path": script_path,
            "cwd": skill_dir or old_cwd,
            "in_process": True,
        }
    finally:
        if added_sys_path:
            with suppress(ValueError):
                sys.path.remove(skill_dir)
        os.chdir(old_cwd)


def merge_script_args(args: str, coords: list | None) -> str:
    """把结构化 coords 展开拼接在 args 前，构成脚本命令行参数字符串。

    coords 元素为 [x, y] 坐标对（脚本契约的 0-1000 相对坐标），按序展开；
    非法结构抛 ValueError，由工具层捕获后反馈模型自纠。浮点坐标取整，
    避免脚本 int("500.0") 解析失败。
    """
    parts: list[str] = []
    for pair in coords or []:
        if not (isinstance(pair, (list, tuple)) and len(pair) == 2 and all(isinstance(v, (int, float)) for v in pair)):
            raise ValueError(f"coords 格式必须为 [[x, y], ...]，非法元素: {pair!r}")
        parts.append(f"{int(round(pair[0]))} {int(round(pair[1]))}")
    if args and args.strip():
        parts.append(args.strip())
    return " ".join(parts)


async def run_skill_script_impl(
    skill_name: str, script_name: str, args: str = "", timeout: int = 300, coords: list | None = None
) -> str:
    """执行技能脚本的实现（进程内优先，回退子进程）。

    供 skill_tools 的 run_skill_script 工具与回放层直接复用。
    coords 为结构化坐标参数 [[x, y], ...]（0-1000 相对坐标），与 args
    合并后下发（坐标在前、非坐标参数在后），脚本统一从 argv 解析。
    """
    args = merge_script_args(args, coords)
    script_path = skill_manager.get_script_path(skill_name, script_name)
    if not script_path:
        scripts = skill_manager.list_scripts(skill_name)
        available = ", ".join(scripts) if scripts else "无"
        return json.dumps(
            {"success": False, "error": f"脚本 '{script_name}' 未在技能 '{skill_name}' 中找到。可用脚本: {available}"},
            ensure_ascii=False,
        )

    skill_dir = skill_manager.get_skill_dir(skill_name)

    if script_name.endswith(".py") and _python_skill_has_in_process_entrypoint(script_path):
        logger.info(f"[SkillScript] Running in-process: skill={skill_name}, script={script_name}, cwd={skill_dir}")
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(
                    _run_python_skill_script_in_process_sync,
                    skill_name,
                    script_name,
                    script_path,
                    skill_dir,
                    args,
                ),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            result = {
                "success": False,
                "returncode": -1,
                "stdout": "",
                "stderr": "",
                "output": f"In-process Python script timed out after {timeout} seconds",
                "truncated": False,
                "script_path": script_path,
                "cwd": skill_dir or os.getcwd(),
                "timeout": True,
                "in_process": True,
            }

        if not result.get("fallback_to_subprocess"):
            logger.info(
                f"[SkillScript] In-process result: success={result['success']}, returncode={result['returncode']}"
            )
            return json.dumps(result, ensure_ascii=False)

        logger.info(f"[SkillScript] Python script has no in-process entrypoint, fallback to subprocess: {script_name}")
    elif script_name.endswith(".py"):
        logger.info(f"[SkillScript] Python script has no in-process entrypoint, use subprocess: {script_name}")

    if script_name.endswith(".sh"):
        command = f"bash {shlex.quote(script_path)}"
    elif script_name.endswith(".py"):
        command = f"python3 {shlex.quote(script_path)}"
    elif script_name.endswith(".js"):
        command = f"node {shlex.quote(script_path)}"
    else:
        command = shlex.quote(script_path)

    if args:
        command += f" {args}"

    logger.info(f"[SkillScript] Running: skill={skill_name}, script={script_name}, cwd={skill_dir}")
    logger.info(f"[SkillScript] Command: {command}")

    result = await asyncio.to_thread(
        _run_shell_command_sync,
        command,
        skill_dir,
        timeout,
    )

    logger.info(f"[SkillScript] Result: success={result['success']}, returncode={result['returncode']}")
    return json.dumps(result, ensure_ascii=False)
