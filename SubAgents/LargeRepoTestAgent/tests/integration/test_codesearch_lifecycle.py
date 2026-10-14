"""Bounded native regressions; never open the user's repository or indexes."""

import json
import os
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("LRTA_CODESEARCH_BIN"), reason="Installed CodeSearch regression"
)


def run_native(script, timeout=30):
    package = Path(os.environ["LRTA_CODESEARCH_BIN"]).resolve().parents[2]
    adapter = (package / "dist/core/kuzu/kuzu-adapter.js").as_uri()
    program = f"""
import assert from 'node:assert/strict';
import {{initKuzu, closeKuzu}} from {json.dumps(adapter)};
{script}
"""
    result = subprocess.run(
        ["node", "--expose-gc", "--input-type=module", "-e", program],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_multi_statement_results_keep_owner_alive():
    run_native("""
for (let i = 0; i < 5; i++) {
  const {conn} = await initKuzu(':memory:');
  const results = await conn.query('RETURN 1 AS a; RETURN 2 AS b; RETURN 3 AS c');
  assert.equal(results.length, 3);
  assert.deepEqual(await results[0].getAll(), [{a: 1}]);
  global.gc();
  assert.deepEqual(await results[2].getAll(), [{c: 3}]);
  assert.deepEqual(await results[1].getAll(), [{b: 2}]);
  assert.ok(results.every(result => result._isClosed));
  await closeKuzu();
  global.gc();
}
""")


def test_connection_shutdown_waits_for_result_reading():
    run_native("""
for (let i = 0; i < 5; i++) {
  const {conn} = await initKuzu(':memory:');
  const result = await conn.query('UNWIND range(1, 100) AS x RETURN x');
  const reading = result.getAll();
  const closing = conn.close();
  assert.equal(conn.close(), closing);
  const rows = await reading;
  await closing;
  assert.equal(rows.length, 100);
  assert.equal(rows[99].x, 100);
  assert.ok(result._isClosed);
  await assert.rejects(conn.query('RETURN 1'), /closing/);
  await closeKuzu();
  global.gc();
}
""")


def test_database_shutdown_waits_for_connection_and_metadata_reads():
    run_native("""
const {db, conn} = await initKuzu(':memory:');
const result = await conn.query('UNWIND range(1, 50) AS x RETURN x');
const metadata = result.getColumnNames();
const reading = result.getAll();
const closing = db.close();
assert.equal(db.close(), closing);
assert.deepEqual(await metadata, ['x']);
assert.equal((await reading).length, 50);
await closing;
assert.ok(result._isClosed);
assert.ok(conn._isClosed);
await closeKuzu();
global.gc();
""")


def test_explicit_result_close_waits_for_inflight_read():
    run_native("""
const {conn} = await initKuzu(':memory:');
const result = await conn.query('UNWIND range(1, 100) AS x RETURN x');
const reading = result.getAll();
result.close();
assert.equal((await reading).length, 100);
assert.ok(result._isClosed);
await closeKuzu();
global.gc();
""")


def test_close_errors_are_not_swallowed():
    run_native("""
const {db, conn} = await initKuzu(':memory:');
const close = conn.close;
conn.close = async () => { throw new Error('Injected connection close failure'); };
await assert.rejects(closeKuzu(), /Injected connection close failure/);
assert.ok(!db._isClosed);
conn.close = close;
await closeKuzu();
assert.ok(db._isClosed);
global.gc();
""")


@pytest.mark.parametrize("method", ["query", "execute"])
def test_shutdown_waits_for_pending_query(method):
    run_native(
        """
const {db, conn} = await initKuzu(':memory:');
const text = 'UNWIND range(1, 100) AS x RETURN x';
const method = METHOD;
const statement = method === 'execute' ? await conn.prepare(text) : text;
const querying = conn[method](statement);
const closing = db.close();
const result = await querying;
await closing;
assert.ok(result._isClosed);
assert.ok(conn._isClosed);
assert.ok(db._isClosed);
await closeKuzu();
global.gc();
""".replace("METHOD", json.dumps(method))
    )
