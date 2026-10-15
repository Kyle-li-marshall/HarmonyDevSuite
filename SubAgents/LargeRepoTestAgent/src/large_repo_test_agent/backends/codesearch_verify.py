"""Read-only, fresh-process health check before publishing a CodeSearch index."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from ..util import AgentError

VERIFY_SCRIPT = r"""
const {createRequire} = require('node:module');
const path = require('node:path');
const kuzu = createRequire(path.resolve(process.argv[1]))('kuzu');
const root = path.resolve(process.argv[2]);
const db = new kuzu.Database(path.join(root, 'kuzu'), 256 * 1024 * 1024, true, true);
const conn = new kuzu.Connection(db);
async function query(text) {
  const result = await conn.query(text);
  const results = Array.isArray(result) ? result : [result];
  try { return await results[0].getAll(); }
  finally { for (const item of results) item.close(); }
}
async function verify() {
  const indexes = await query('CALL SHOW_INDEXES() RETURN *');
  const checked = [];
  for (const table of ['File', 'Function', 'Class', 'Method']) {
    const name = table.toLowerCase() + '_fts';
    if (!indexes.some(item => item.table_name === table && item.index_name === name
      && item.index_type === 'FTS' && item.extension_loaded)) {
      throw new Error('Missing or unavailable FTS index: ' + name);
    }
    await query("CALL QUERY_FTS_INDEX('" + table + "', '" + name +
      "', 'lrta_health_probe') RETURN node.id, score LIMIT 1");
    checked.push(name);
  }
  const edges = await query('MATCH ()-[r:CodeRelation]->() RETURN count(r) AS count');
  await conn.close();
  await db.close();
  console.log(JSON.stringify({status: 'passed', fresh_process: true, read_only: true,
    fts_indexes: checked, relationship_count: Number(edges[0].count)}));
}
verify().catch(async error => {
  console.error(error.stack || String(error));
  process.exitCode = 1;
  try { await conn.close(); } catch {}
  try { await db.close(); } catch {}
});
"""


def verify_index(command: list[str], index: Path, env: dict, timeout: int) -> dict:
    cli = Path(command[-1]).resolve()
    log = index.parent / "verify.log"
    try:
        with log.open("w") as errors:
            completed = subprocess.run(
                [command[0], "-e", VERIFY_SCRIPT, str(cli), str(index)],
                env=env,
                stdout=subprocess.PIPE,
                stderr=errors,
                text=True,
                timeout=timeout,
            )
    except subprocess.TimeoutExpired as exc:
        raise AgentError(
            "backend_verification_failed", "Fresh-process index check timed out", log=str(log)
        ) from exc
    if completed.returncode:
        raise AgentError(
            "backend_verification_failed",
            "Fresh-process index check failed; snapshot not published",
            returncode=completed.returncode,
            log=str(log),
        )
    try:
        result = json.loads(completed.stdout)
    except (ValueError, TypeError) as exc:
        raise AgentError("backend_verification_failed", "Invalid index check result") from exc
    if not isinstance(result, dict) or result.get("status") != "passed":
        raise AgentError("backend_verification_failed", "Index check did not pass")
    return result
