"""分层架构依赖方向测试。

依据 docs/specs/01-architecture.md §2 的依赖矩阵，用 AST 静态分析
AutoTest 各层模块的 import，断言只能往下依赖、禁止反向依赖。

- report → 仅 common
- execution → driver + common
- driver → 仅 common
- common → 无业务层（report/execution/driver）
- testcase_preprocessor → 仅 common
- 装配入口（main.py / AutoTest/cli.py）可跨层，豁免。
"""

import ast
from pathlib import Path

from AutoTest import __file__ as _autotest_init

ROOT = Path(_autotest_init).resolve().parent
PROJECT_ROOT = ROOT.parent

# 装配入口：允许跨层组装，豁免依赖方向检查
_ASSEMBLY_FILES = {
    PROJECT_ROOT / "main.py",
    ROOT / "cli.py",
}

# 层 -> 允许依赖的层（不含同层与自身，同层天然允许）
_ALLOWED_DEPENDENCIES = {
    "report": {"common"},
    "execution": {"common", "driver"},
    "driver": {"common"},
    "common": set(),
    "testcase_preprocessor": {"common"},
}

# 顶层目录 -> 层名
_TOP_LEVEL_TO_LAYER = {
    "report": "report",
    "execution": "execution",
    "driver": "driver",
    "common": "common",
}


def _resolve_layer(file_path: Path) -> str | None:
    """根据文件路径解析其所属层。

    - AutoTest/<layer>/... -> 对应层
    - testcase_preprocessor/ -> 独立顶层功能
    - 其他 -> None（不参与检查）
    """
    rel = file_path.relative_to(ROOT.parent)
    parts = rel.parts
    if not parts:
        return None
    if parts[0] == "AutoTest":
        if len(parts) < 2:
            return None
        return _TOP_LEVEL_TO_LAYER.get(parts[1])
    if parts[0] == "testcase_preprocessor":
        return "testcase_preprocessor"
    return None


def _target_layer(imported_module: str) -> str | None:
    """将 import 的 AutoTest.* 模块名映射到目标层。"""
    if imported_module == "AutoTest":
        return None
    parts = imported_module.split(".")
    if len(parts) < 2:
        return None
    return _TOP_LEVEL_TO_LAYER.get(parts[1])


def _collect_autotest_imports(file_path: Path) -> list[tuple[int, str]]:
    """解析文件中的 AutoTest.* import，返回 (行号, 模块名)。"""
    try:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
    except (SyntaxError, UnicodeDecodeError):
        return []

    imports: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("AutoTest"):
                    imports.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module.startswith("AutoTest"):
                imports.append((node.lineno, module))
    return imports


def _iter_checked_files() -> list[Path]:
    """收集所有参与架构检查的 Python 文件。"""
    files: list[Path] = []
    for base in (ROOT, ROOT.parent / "testcase_preprocessor"):
        for path in base.rglob("*.py"):
            if "__pycache__" in path.parts or "tmp_hypium" in path.parts:
                continue
            if path in _ASSEMBLY_FILES:
                continue
            files.append(path)
    return files


def _dependency_violations() -> list[tuple[str, int, str, str, str]]:
    """返回所有依赖方向违规：(文件, 行号, 源层, 目标层, import 语句)。"""
    violations: list[tuple[str, int, str, str, str]] = []
    for file_path in _iter_checked_files():
        source_layer = _resolve_layer(file_path)
        if source_layer is None:
            continue
        allowed = _ALLOWED_DEPENDENCIES[source_layer]
        for lineno, module in _collect_autotest_imports(file_path):
            target_layer = _target_layer(module)
            if target_layer is None or target_layer == source_layer:
                continue
            if target_layer not in allowed:
                rel = file_path.relative_to(PROJECT_ROOT).as_posix()
                violations.append((rel, lineno, source_layer, target_layer, module))
    return violations


class TestDependencyDirection:
    def test_no_reverse_dependencies(self):
        violations = _dependency_violations()
        assert not violations, "存在违反依赖方向的 import:\n" + "\n".join(
            f"  {file}:{lineno}  {source_layer} -> {target_layer}  ({stmt})"
            for file, lineno, source_layer, target_layer, stmt in violations
        )

    def test_common_has_no_business_dependency(self):
        """公共层不得 import 任何业务层。"""
        common_dir = ROOT / "common"
        for path in common_dir.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            for _, module in _collect_autotest_imports(path):
                layer = _target_layer(module)
                assert layer in (None, "common"), f"{path.name} 依赖业务层: {module}"

    def test_autotest_does_not_import_frontend_modules(self):
        """AutoTest 后端能力不得依赖 dashboard 或 testcase-manager。"""
        forbidden = ("dashboard", "testcase_manager")
        for path in ROOT.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    modules = [node.module or ""]
                for module in modules:
                    assert not module.startswith(forbidden), (
                        f"{path} 违反前后台依赖方向: {module}"
                    )
