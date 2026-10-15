from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

import yaml

from .util import AgentError, bounded_int, digest

PERMISSION_MODES = ("default", "acceptEdits", "dontAsk", "bypassPermissions")

EXTENSIONS = {
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".ets": "arkts",
    ".js": "javascript",
    ".jsx": "javascript",
    ".py": "python",
    ".c": "c",
    ".h": "cpp",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".xml": "xml",
    ".json": "json",
    ".json5": "text",
    ".yaml": "text",
    ".yml": "text",
    ".gradle": "text",
    ".properties": "text",
    ".toml": "text",
    ".md": "text",
    ".txt": "text",
    ".cmake": "text",
    ".proto": "text",
    ".swift": "text",
    ".m": "text",
    ".mm": "text",
}


@dataclass
class Config:
    repo_path: Path
    runtime_dir: Path
    name: str = "repository"
    build_target: str = "unspecified"
    shard_count: int = 16
    include_untracked: bool = True
    exclude: list[str] = field(
        default_factory=lambda: [
            ".git",
            ".venv",
            "node_modules",
            "build",
            "dist",
            ".gradle",
            "runtime",
            "__pycache__",
        ]
    )
    modules: dict[str, str] = field(default_factory=dict)
    aliases: dict[str, list[str]] = field(default_factory=dict)
    max_file_bytes: int = 16 * 1024 * 1024
    max_ast_nodes: int = 1_000_000
    chunk_lines: int = 60
    chunk_chars: int = 6000
    context_tokens: int = 12000
    context_graph_tokens: int = 2400
    context_max_reads: int = 8
    context_frontier_limit: int = 12
    context_graph_depth: int = 2
    context_graph_nodes: int = 48
    context_graph_edges: int = 96
    context_graph_fanout: int = 12
    context_read_lines: int = 160
    require_source_checks: bool = False
    index_compatibility: Path | None = None
    resource_locales: list[str] = field(default_factory=lambda: ["default"])
    max_no_progress_rounds: int = 2
    max_context_rounds: int = 8
    max_total_context_tokens: int = 64000
    lease_seconds: int = 1800
    graph_mode: str = "on_demand"
    search_shard_limit: int = 8
    retrieval_backend: str = "native"
    backend_fallback: bool = False
    codesearch_command: list[str] = field(default_factory=list)
    codesearch_index: Path | None = None
    backend_timeout_seconds: int = 60
    backend_max_bytes: int = 2 * 1024 * 1024
    metrics_enabled: bool = False
    experiment_id: str = ""
    experiment_lock: Path | None = None
    claude_command: str = "claude"
    model: str | None = None
    permission_mode: str = "default"
    claude_settings: Path | None = None

    @property
    def repo_id(self) -> str:
        return digest(str(self.repo_path))[:20]

    @property
    def index_root(self) -> Path:
        return self.runtime_dir / "indexes" / self.repo_id

    @property
    def fingerprint(self) -> str:
        # Only source interpretation settings invalidate repository indexes.
        keys = (
            "build_target",
            "shard_count",
            "include_untracked",
            "exclude",
            "modules",
            "max_file_bytes",
            "max_ast_nodes",
            "chunk_lines",
            "chunk_chars",
            "graph_mode",
        )
        values = asdict(self)
        return digest({key: values[key] for key in keys})


def host_options(config: Config, *, claude=None, model=None, permission_mode=None) -> dict:
    options = {
        "claude": config.claude_command if claude is None else claude,
        "model": config.model if model is None else model,
        "permission_mode": config.permission_mode if permission_mode is None else permission_mode,
    }
    for key in ("claude", "model"):
        value = options[key]
        if key == "model" and value is None:
            continue
        if not isinstance(value, str) or not value.strip() or "\0" in value or "\n" in value:
            raise AgentError("invalid_config", f"{key} must be a nonempty executable/model name")
    if options["permission_mode"] not in PERMISSION_MODES:
        raise AgentError("invalid_config", f"permission_mode must be one of {PERMISSION_MODES}")
    if "/" in options["claude"] or options["claude"].startswith("~"):
        options["claude"] = str(Path(options["claude"]).expanduser().resolve())
    return options


def load_config(path: Path) -> Config:
    path = path.resolve()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise AgentError("invalid_config", str(exc)) from exc
    if not isinstance(data, dict) or "repo_path" not in data:
        raise AgentError("invalid_config", "A mapping with repo_path is required")
    unknown = set(data) - {f.name for f in fields(Config)}
    if unknown:
        raise AgentError("invalid_config", f"Unknown settings: {sorted(unknown)}")
    data.setdefault("runtime_dir", "./runtime")
    for key in (
        "repo_path",
        "runtime_dir",
        "codesearch_index",
        "experiment_lock",
        "index_compatibility",
        "claude_settings",
    ):
        if data.get(key) is not None:
            if not isinstance(data[key], str) or not data[key].strip():
                raise AgentError("invalid_config", f"{key} must be a nonempty path string")
            data[key] = (path.parent / Path(data[key]).expanduser()).resolve()
    config = Config(**data)
    host_options(config)
    if "/" in config.claude_command or config.claude_command.startswith("~"):
        config.claude_command = str(
            (path.parent / Path(config.claude_command).expanduser()).resolve()
        )
    if config.claude_settings is not None and not config.claude_settings.is_file():
        raise AgentError("invalid_config", "claude_settings must reference an existing file")
    if type(config.metrics_enabled) is not bool:
        raise AgentError("invalid_config", "metrics_enabled must be boolean")
    if type(config.require_source_checks) is not bool:
        raise AgentError("invalid_config", "require_source_checks must be boolean")
    if not isinstance(config.experiment_id, str) or (
        config.metrics_enabled and not config.experiment_id.strip()
    ):
        raise AgentError("invalid_config", "Metrics require a nonempty experiment_id")
    if config.experiment_lock and not config.metrics_enabled:
        raise AgentError("invalid_config", "An experiment lock requires metrics_enabled")
    if config.graph_mode not in ("on_demand", "materialized"):
        raise AgentError("invalid_config", "graph_mode must be on_demand or materialized")
    if config.retrieval_backend not in ("native", "codesearch"):
        raise AgentError("invalid_config", "retrieval_backend must be native or codesearch")
    if type(config.backend_fallback) is not bool:
        raise AgentError("invalid_config", "backend_fallback must be boolean")
    if not isinstance(config.codesearch_command, list) or any(
        not isinstance(arg, str) or not arg or "\0" in arg for arg in config.codesearch_command
    ):
        raise AgentError("invalid_config", "codesearch_command must be an argument array")
    if config.retrieval_backend == "codesearch" and not config.codesearch_command:
        raise AgentError("invalid_config", "codesearch requires an installed CLI command")
    for i, argument in enumerate(config.codesearch_command):
        executable_path = i == 0 and ("/" in argument or argument.startswith("~"))
        script_path = (
            i > 0
            and not argument.startswith("-")
            and Path(argument).suffix in {".js", ".cjs", ".mjs"}
        )
        if executable_path or script_path:
            config.codesearch_command[i] = str(
                (path.parent / Path(argument).expanduser()).resolve()
            )
    if any(
        not isinstance(getattr(config, key), str) or not getattr(config, key).strip()
        for key in ("name", "build_target")
    ):
        raise AgentError("invalid_config", "name and build_target must be nonempty strings")
    if type(config.include_untracked) is not bool:
        raise AgentError("invalid_config", "include_untracked must be boolean")
    if not isinstance(config.exclude, list) or not all(
        isinstance(item, str) and item for item in config.exclude
    ):
        raise AgentError("invalid_config", "exclude must be a list of nonempty patterns")
    if not isinstance(config.modules, dict) or any(
        not isinstance(key, str)
        or not key
        or Path(key).is_absolute()
        or ".." in Path(key).parts
        or not isinstance(value, str)
        or not value
        for key, value in config.modules.items()
    ):
        raise AgentError("invalid_config", "modules must map relative prefixes to nonempty names")
    if not config.repo_path.is_dir():
        raise AgentError("invalid_config", f"Repository not found: {config.repo_path}")
    if config.runtime_dir == config.repo_path or config.repo_path.is_relative_to(
        config.runtime_dir
    ):
        raise AgentError("invalid_config", "runtime_dir must not contain the source repository")
    for name, low, high in (
        ("shard_count", 1, 256),
        ("max_file_bytes", 1024, 128 * 1024 * 1024),
        ("max_ast_nodes", 100, 5_000_000),
        ("chunk_lines", 1, 500),
        ("chunk_chars", 256, 32000),
        ("context_tokens", 512, 64000),
        ("context_graph_tokens", 256, 16000),
        ("context_max_reads", 1, 20),
        ("context_frontier_limit", 1, 50),
        ("context_graph_depth", 0, 6),
        ("context_graph_nodes", 1, 500),
        ("context_graph_edges", 1, 1000),
        ("context_graph_fanout", 1, 100),
        ("context_read_lines", 1, 300),
        ("max_no_progress_rounds", 1, 10),
        ("max_context_rounds", 0, 100),
        ("max_total_context_tokens", 0, 1_000_000),
        ("lease_seconds", 30, 86400),
        ("search_shard_limit", 1, 256),
        ("backend_timeout_seconds", 1, 3600),
        ("backend_max_bytes", 1024, 32 * 1024 * 1024),
    ):
        value = getattr(config, name)
        if type(value) is not int:
            raise AgentError("invalid_config", f"{name} must be an integer")
        bounded_int(value, low, high, name)
    if not isinstance(config.aliases, dict) or any(
        not isinstance(key, str)
        or not key
        or not isinstance(v, list)
        or len(v) > 100
        or not all(isinstance(s, str) and len(s) <= 300 for s in v)
        for key, v in config.aliases.items()
    ):
        raise AgentError("invalid_config", "aliases must map strings to lists of strings")
    if (
        not isinstance(config.resource_locales, list)
        or not 1 <= len(config.resource_locales) <= 8
        or any(
            not isinstance(locale, str) or not locale or len(locale) > 40
            for locale in config.resource_locales
        )
        or len(set(config.resource_locales)) != len(config.resource_locales)
    ):
        raise AgentError("invalid_config", "resource_locales needs 1..8 unique locale names")
    return config
