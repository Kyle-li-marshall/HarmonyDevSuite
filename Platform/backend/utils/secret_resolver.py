"""Secret resolver for the single-machine SUITE backend.

Closes SEC-03: real API keys and tokens must never live in Git-tracked
files. Instead, runtime.yaml keeps only non-secret references
(`api_key_env: UI_VISUAL_MODEL_API_KEY`) and the actual secret value is
resolved at runtime from, in priority order:

1. Process environment variable.
2. Root `.env` (gitignored, mode 0600).
3. Not configured (returns None).

The resolver never logs or returns secret values to callers that did not
ask for them. Configuration API endpoints use `is_configured(name)` to
report only whether a secret is present, never the value itself.

This is NOT a vault. The trust model is ADR-0001: the local user is the
trust root, and any process running as that user can already read `.env`.
The resolver exists to keep secrets OUT of Git, not OUT of the local user.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Iterable


class SecretResolver:
    """Resolve secret values by env-var name, with a writable .env backing store.

    The `.env` file is parsed with a minimal format:
    - one `KEY=VALUE` per line
    - lines starting with `#` are comments
    - surrounding `"` or `'` around VALUE are stripped
    - empty values are treated as "not set"

    The file is read once per process and cached. To force a re-read
    (e.g. after the configuration API writes a new secret), call `reload()`.
    """

    def __init__(self, env_path: Path | None = None) -> None:
        self._env_path = env_path
        self._loaded = False
        self._env_vars: dict[str, str] = {}

    def _load_env(self) -> None:
        if self._loaded:
            return
        self._env_vars = {}
        path = self._env_path
        if path and path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                if not key:
                    continue
                value = value.strip()
                if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
                    value = value[1:-1]
                self._env_vars[key] = value
        self._loaded = True

    def reload(self) -> None:
        """Drop the cache; next `resolve` re-reads `.env`."""
        self._loaded = False
        self._env_vars = {}

    def resolve(self, env_var_name: str) -> str | None:
        """Return the secret value, or None if not configured.

        Priority: process environment variable > .env > None.
        An empty string is treated as "not configured" and returns None.
        """
        if not env_var_name:
            return None
        self._load_env()
        if env_var_name in os.environ:
            value = os.environ[env_var_name]
            return value or None
        value = self._env_vars.get(env_var_name)
        return value or None

    def is_configured(self, env_var_name: str) -> bool:
        """Return True if a non-empty value is available for `env_var_name`."""
        return self.resolve(env_var_name) is not None

    def source(self, env_var_name: str) -> str | None:
        """Return a non-sensitive string describing where the value comes from.

        One of: "process_env", "dotenv", or None (not configured).
        Use this in API responses instead of ever exposing the value.
        """
        if not env_var_name:
            return None
        if env_var_name in os.environ and os.environ[env_var_name]:
            return "process_env"
        self._load_env()
        if self._env_vars.get(env_var_name):
            return "dotenv"
        return None

    def set(self, env_var_name: str, value: str) -> None:
        """Atomically write or update a secret in `.env`.

        Does NOT touch the process environment: callers that want the new
        value to take effect for the current process should also export it
        themselves. The configuration API uses this to persist a secret
        the user just typed, while runtime reads use `resolve()` which
        will pick up the new value on the next `reload()`.

        If a process environment variable of the same name already exists,
        the value is written to `.env` for persistence across restarts,
        but `resolve()` will keep returning the process env value (higher
        priority). The API must surface this to the caller.
        """
        if not env_var_name:
            raise ValueError("env_var_name must not be empty")
        if not isinstance(value, str):
            raise TypeError("value must be a string")

        path = self._env_path
        if path is None:
            raise RuntimeError("SecretResolver has no .env path; cannot write")

        path.parent.mkdir(parents=True, exist_ok=True)

        # Read existing entries, replacing or appending the target key.
        existing: dict[str, str] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                if "=" not in stripped:
                    continue
                k, _, v = stripped.partition("=")
                existing[k.strip()] = v.strip()

        existing[env_var_name] = value

        # Atomic write: temp file in same dir, fsync, rename.
        lines = [f"{k}={v}" for k, v in existing.items()]
        content = "\n".join(lines) + "\n"

        tmp_fd, tmp_path = tempfile.mkstemp(
            prefix=".env-", suffix=".tmp", dir=str(path.parent)
        )
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, str(path))
        finally:
            if Path(tmp_path).exists():
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        # Drop cache so next resolve() picks up the new value (subject to
        # process env priority).
        self.reload()

    def known_keys(self) -> Iterable[str]:
        """Return the set of keys currently in `.env` (for diagnostics only)."""
        self._load_env()
        return sorted(self._env_vars.keys())
