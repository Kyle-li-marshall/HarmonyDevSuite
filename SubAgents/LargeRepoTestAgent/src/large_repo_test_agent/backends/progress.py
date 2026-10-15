"""Observe CodeSearch progress boundaries without changing its installed runtime."""

from __future__ import annotations

import codecs
import os
import re
import selectors
import signal
import subprocess
import time

from ..telemetry import span
from ..util import AgentError

PHASES = (
    ("Scanning files", "codesearch.scan"),
    ("Building structure", "codesearch.structure"),
    ("Parsing code", "codesearch.parse_and_relations"),
    ("Resolving imports", "codesearch.import_resolution"),
    ("Tracing calls", "codesearch.call_resolution"),
    ("Extracting inheritance", "codesearch.inheritance"),
    ("Detecting communities", "codesearch.communities"),
    ("Detecting processes", "codesearch.processes"),
    ("Pipeline complete", "codesearch.pipeline_finalize"),
    ("Loading into KuzuDB", "codesearch.graph_import"),
    ("Creating search indexes", "codesearch.fulltext_index"),
    ("Saving metadata", "codesearch.finalize"),
)
PROGRESS = re.compile(r"\[\d+%\]\s*(.*)")


def run_observed(config, command, env, log):
    """Keep the existing log/return-code contract, including timeout cleanup."""
    with selectors.DefaultSelector() as selector:
        process = subprocess.Popen(
            command,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        selector.register(process.stdout, selectors.EVENT_READ)
        deadline = time.monotonic() + config.backend_timeout_seconds
        current = span(config, "codesearch.startup", measurement="codesearch_progress_boundary")
        current.__enter__()
        pending = ""
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")

        def observe(line):
            nonlocal current
            match = PROGRESS.search(line)
            if not match:
                return
            for marker, name in PHASES:
                if match[1].startswith(marker):
                    current.__exit__(None, None, None)
                    current = span(config, name, measurement="codesearch_progress_boundary")
                    current.__enter__()
                    break

        try:
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, config.backend_timeout_seconds)
                for key, _ in selector.select(min(remaining, 0.2)):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    text = decoder.decode(chunk)
                    log.write(text)
                    log.flush()
                    pending += text
                    while "\n" in pending:
                        line, pending = pending.split("\n", 1)
                        observe(line)
                    if len(pending) > 65536:
                        pending = pending[-65536:]
            if pending:
                observe(pending)
            returncode = process.wait(timeout=max(0.001, deadline - time.monotonic()))
            if returncode:
                error = AgentError("backend_build_failed", "CodeSearch process failed")
                current.__exit__(type(error), error, None)
            else:
                current.__exit__(None, None, None)
            current = None
            return subprocess.CompletedProcess(command, returncode)
        except BaseException as exc:
            if current is not None:
                current.__exit__(type(exc), exc, exc.__traceback__)
                current = None
            raise
        finally:
            # Kill descendants too; a timed-out worker must not hold database files open.
            if process.poll() is None or selector.get_map():
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            process.wait()
            process.stdout.close()
