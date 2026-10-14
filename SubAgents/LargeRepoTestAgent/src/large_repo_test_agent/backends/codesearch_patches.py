"""Version-checked fixes for the pinned, obfuscated CodeSearch release archive."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from ..util import AgentError, atomic_json, file_hash, read_json

PATCH_LEVEL = "lrta-codesearch-20260923-v4"
PATCHED_HASHES = {
    "dist/cli/analyze.js": "a6fbcb6ad838871b167ee3fa3586bf49954eaa140c8c55e47b3ac634f93c2ce8",
    "dist/core/kuzu/kuzu-adapter.js": "79ffc41783a962dd4413a524ac3148447a2a0dddfd4cbadecc0004021f01a249",
    "dist/core/ingestion/workers/worker-pool.js": "9fdd575838a648155e27d36f9ae60b60e0e6857106684150642c4f18bff4c187",
    "dist/core/ingestion/workers/parse-worker.js": "19aabb1378374a28ab97f42a3d0e3a6c44cd54bdf58d82eeca3551260f3dc8a9",
    "dist/core/ingestion/parsing-processor.js": "45cc32e9ad34ef1328403d5c51d05c2fc8973346b9ee3506236198994e4e3391",
    "dist/core/ingestion/call-processor.js": "aba4df13cf43c0225f8b79f3cca7001264edf70487920ea83b1840d9471962df",
    "dist/core/ingestion/filesystem-walker.js": "bb274e11a79cbdbb97bd85d060b605d63d7a151575c5f1f7e649c3fbdebe4137",
}
PREVIOUS_HASHES = {
    "dist/core/kuzu/kuzu-adapter.js": {
        "c5be79b3b8b0753447e23375c28b1e52c77512c4dc8619832336e870bc76bbf4": 10,
    },
    "dist/core/ingestion/workers/parse-worker.js": {
        "00c8aa6d94153058c6009904c4393445f32c64e05cf1f9abb019b6fd65571cfa": 3,
        "c76c75fd1c8fd27bb407240660d25da9cb8c55d3e6fa1b15e8c93f43ce540f5e": 4,
    },
    "dist/core/ingestion/parsing-processor.js": {
        "2bc283844082238467f3398c71667a88f6e6bfdf28995e306c7aaebbf06f2f6e": 1,
        "6e97f06aef20d18cff4fe35ba5a16ab91797adeeed9c13eabb1c85f28440c83f": 2,
    },
}

APPEND_HELPER = "function lrtaAppend(target,values){for(const value of values)target.push(value);}"

# Retained only to upgrade the attested v3 runtime without reinstalling dependencies.
CONNECTION_HELPER_V3 = """
function lrtaConnection(database) {
  const connection = new _0x35fa4d.Connection(database);
  const results = new Set(), pending = new Set();
  let closing = false;
  for (const method of ['query', 'execute']) {
    const original = connection[method].bind(connection);
    connection[method] = async (...args) => {
      if (closing) throw new Error('CodeSearch connection is closing');
      const promise = original(...args);
      pending.add(promise);
      try {
        const value = await promise;
        for (const result of Array.isArray(value) ? value : [value]) {
          results.add(result);
          const close = result.close.bind(result);
          result.close = () => { try { return close(); } finally { results.delete(result); } };
          const getAll = result.getAll.bind(result);
          result.getAll = async (...readArgs) => {
            try { return await getAll(...readArgs); } finally { result.close(); }
          };
        }
        return value;
      } finally { pending.delete(promise); }
    };
  }
  const close = connection.close.bind(connection);
  connection.close = async () => {
    closing = true;
    await Promise.allSettled([...pending]);
    for (const result of results) result.close();
    await close();
  };
  return connection;
}
"""
CONNECTION_HELPER = Path(__file__).with_name("codesearch_lifecycle.js").read_text(encoding="utf-8")


def append_patch(target: str, method: str, values: str) -> tuple[str, str]:
    return f"{target}[{method}](...{values})", f"lrtaAppend({target},{values})"


# Keep changes small and fail closed when an upstream file is not the reviewed version.
PATCHES = {
    "dist/core/kuzu/kuzu-adapter.js": (
        "2f451627fb437f0bcd3e34c95f18c35b87b894877e21d17f855bf9f903763016",
        (
            ("export const initKuzu=", CONNECTION_HELPER_V3 + "export const initKuzu="),
            ("new _0x35fa4d[\x27Connection\x27](db)", "lrtaConnection(db)"),
            ("new _0x35fa4d[\x27Connection\x27](_0x1e7105)", "lrtaConnection(_0x1e7105)"),
            ("new _0x35fa4d[\x27Connection\x27](_0x12c153)", "lrtaConnection(_0x12c153)"),
            ("new _0x35fa4d[\x27Connection\x27](_0x1f483a)", "lrtaConnection(_0x1f483a)"),
            ("new _0x35fa4d[(_0x4b070a(0x20a))](_0x989939)", "lrtaConnection(_0x989939)"),
            ("new _0x35fa4d[(_0x478c97(0x20a))](_0x3b4ab1)", "lrtaConnection(_0x3b4ab1)"),
            ("new _0x35fa4d[(_0x1e6b81(0x20a))](_0x414e28)", "lrtaConnection(_0x414e28)"),
            ("new _0x35fa4d[(_0x23bb5a(0x20a))](_0x574f9e)", "lrtaConnection(_0x574f9e)"),
            ("new _0x35fa4d[(_0x4158d1(0x20a))](_0x4a17d5)", "lrtaConnection(_0x4a17d5)"),
            (CONNECTION_HELPER_V3, CONNECTION_HELPER),
            (
                "export const closeKuzu=async()=>{const _0x2073e5=_0x34b8f6;"
                "if(conn){try{await conn['close']();}catch{}conn=null;}"
                "if(db){try{await db[_0x2073e5(0x285)]();}catch{}db=null;}"
                "currentDbPath=null,ftsLoaded=![];};",
                "export const closeKuzu=async()=>{"
                "if(conn)await conn.close();if(db)await db.close();"
                "conn=null;db=null;currentDbPath=null;ftsLoaded=false;};",
            ),
        ),
    ),
    "dist/cli/analyze.js": (
        "aa977200f402b44437e90b65fbdfd5f01e3fe71c3724391408a3f24b84069c89",
        (("catch(_0x372ed8){}", "catch(_0x372ed8){throw _0x372ed8;}"),),
    ),
    "dist/core/ingestion/workers/worker-pool.js": (
        "e2ecaf38e3c672f974c0d65af30b2f6836fc99e49c70b04f2a4bd7f285197a0d",
        (
            (
                "for(let _0x4011b0=0x0;_0x4011b0<_0x14cf33;_0x4011b0++){"
                "_0x170547['push'](new Worker(_0xbb7609));}",
                "",
            ),
            (
                "const _0x2d40e8=_0x170547[_0x40c47b];",
                "const _0x2d40e8=_0x170547[_0x40c47b]??"
                "(_0x170547[_0x40c47b]=new Worker(_0xbb7609));",
            ),
        ),
    ),
    "dist/core/ingestion/workers/parse-worker.js": (
        "dd985cb16cad40efa8046deb48ec032864695853ac58c114f6c972f62f4cb211",
        (
            (
                "generateId(_0x3edf3a,_0x48aedb+':'+_0x1cc591)",
                "generateId(_0x3edf3a,_0x48aedb+':'+_0x1cc591+':'+_0x387448.startPosition.row)",
            ),
            (
                "generateId(_0x1c7fd8,_0x48aedb+':'+_0x21259c)",
                "generateId(_0x1c7fd8,_0x48aedb+':'+_0x21259c+':'+_0x387448.startPosition.row)",
            ),
            (
                "if(_0x39650b[_0x455a9a(0x197)][_0x455a9a(0x12e)]>0x200*0x400)continue;",
                "if(Buffer.byteLength(_0x39650b.content,'utf8')>"
                "Number(process.env.CODESEARCH_MAX_FILE_BYTES||16777216))"
                "throw new Error('CodeSearch file size limit: '+_0x39650b.path);",
            ),
            (
                "{'bufferSize':0x400*0x100}",
                "{'bufferSize':Math.max(262144,_0x39650b.content.length+1)}",
            ),
            ("const mergeResult=", APPEND_HELPER + "const mergeResult="),
            append_patch("_0x40118e[_0x2ed703(0x1c4)]", "'push'", "_0x7d8335['routes']"),
            append_patch(
                "_0x40118e[_0x2ed703(0x228)]", "_0x2ed703(0x277)", "_0x7d8335[_0x2ed703(0x228)]"
            ),
            append_patch("_0x40118e['calls']", "_0x2ed703(0x277)", "_0x7d8335[_0x2ed703(0x201)]"),
            append_patch("_0x40118e[_0x2ed703(0x21f)]", "'push'", "_0x7d8335['imports']"),
            append_patch("_0x40118e[_0x2ed703(0x18b)]", "_0x2ed703(0x277)", "_0x7d8335['symbols']"),
            append_patch(
                "_0x40118e[_0x2ed703(0x14a)]", "_0x2ed703(0x277)", "_0x7d8335[_0x2ed703(0x14a)]"
            ),
            append_patch(
                "_0x40118e[_0x2ed703(0x1e6)]", "_0x2ed703(0x277)", "_0x7d8335[_0x2ed703(0x1e6)]"
            ),
            append_patch("_0x24fe96[_0x455a9a(0x1c4)]", "_0x455a9a(0x277)", "_0x383bcc"),
            append_patch(
                "_0x3fe6de[_0x522e81(0x24f)]",
                "'push'",
                "extractMiddlewareArg(_0x4db7e9[_0x522e81(0x2c0)])",
            ),
            append_patch(
                "_0x1ac9ab[_0x3436a6(0x24f)]",
                "'push'",
                "extractMiddlewareArg(_0x48469d[_0x3436a6(0x2c0)])",
            ),
            append_patch("_0x1b6df8", "_0x14698f(0x277)", "_0x374c50[_0x14698f(0x24f)]"),
            append_patch("_0x4d3a5a", "_0x193838(0x277)", "_0xed9bec"),
        ),
    ),
    "dist/core/ingestion/parsing-processor.js": (
        "f872f89b995f948c7949765c9901689e7e5429be677fa6b6ab52aa7179125791",
        (
            (
                "if(_0x2d5c2b[_0x2e0664(0x243)][_0x2e0664(0x221)]>0x200*0x400)continue;",
                "if(Buffer.byteLength(_0x2d5c2b.content,'utf8')>"
                "Number(process.env.CODESEARCH_MAX_FILE_BYTES||16777216))"
                "throw new Error('CodeSearch file size limit: '+_0x2d5c2b.path);",
            ),
            (
                "{'bufferSize':0x400*0x100}",
                "{'bufferSize':Math.max(262144,_0x2d5c2b.content.length+1)}",
            ),
            ("export const processParsing=", APPEND_HELPER + "export const processParsing="),
            append_patch("_0x28107e", "_0x3c153b(0x208)", "_0xc1468c[_0x3c153b(0x24e)]"),
            append_patch("_0x1d44b1", "_0x3c153b(0x208)", "_0xc1468c[_0x3c153b(0x20e)]"),
            append_patch("_0x164fc9", "_0x3c153b(0x208)", "_0xc1468c[_0x3c153b(0x20d)]"),
            append_patch("_0xcb7b4", "'push'", "_0xc1468c[_0x3c153b(0x1e9)]"),
        ),
    ),
    "dist/core/ingestion/call-processor.js": (
        "348cde0dd6393a6094b5c93b7d6d08aca5d6a1437be4fbebdcf8ef94244c0a4c",
        (
            (
                "{'bufferSize':0x400*0x100}",
                "{'bufferSize':Math.max(262144,_0x2ae68f.content.length+1)}",
            ),
        ),
    ),
    "dist/core/ingestion/filesystem-walker.js": (
        "e77315f244f65556c0b393df50682cbfdb07c02fb8f3dc5dd29a8d5998753e69",
        (
            (
                "MAX_FILE_SIZE=0x200*0x400",
                "MAX_FILE_SIZE=Number(process.env.CODESEARCH_MAX_FILE_BYTES||16777216)",
            ),
        ),
    ),
}


def apply_patches(package: Path) -> dict:
    manifest = package / "lrta-patches.json"
    if read_json(package / "package.json").get("version") != "0.1.0":
        raise AgentError("codesearch_patch_version", "Patches require reviewed CodeSearch 0.1.0")
    updates, files = {}, {}
    for relative, (original_hash, edits) in PATCHES.items():
        path = package / relative
        current_hash = file_hash(path)
        applied = PREVIOUS_HASHES.get(relative, {}).get(current_hash)
        if current_hash == original_hash or applied is not None:
            source = path.read_text(encoding="utf-8")
            if applied is not None:
                edits = edits[applied:]
            for before, after in edits:
                if source.count(before) != 1:
                    raise AgentError(
                        "codesearch_patch_conflict", f"Patch anchor changed: {relative}"
                    )
                source = source.replace(before, after, 1)
            updates[path] = source
            files[relative] = hashlib.sha256(source.encode()).hexdigest()
            if files[relative] != PATCHED_HASHES[relative]:
                raise AgentError(
                    "codesearch_patch_conflict", f"Unexpected patch output: {relative}"
                )
        elif current_hash == PATCHED_HASHES[relative]:
            files[relative] = current_hash
        else:
            raise AgentError("codesearch_patch_conflict", f"Unreviewed CodeSearch file: {relative}")
    for path, source in updates.items():
        with tempfile.NamedTemporaryFile(
            dir=path.parent, mode="w", encoding="utf-8", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(source)
        os.replace(temporary, path)
    result = {"patch_level": PATCH_LEVEL, "files": files}
    atomic_json(manifest, result)
    return result


def runtime_identity(command: list[str]) -> dict | None:
    if not command:
        return None
    executable = Path(command[-1])
    if not executable.is_file() or executable.name != "index.js":
        return None
    if len(executable.resolve().parents) < 3:
        return None
    package = executable.resolve().parents[2]
    metadata = package / "package.json"
    if not metadata.is_file():
        return None
    info = read_json(metadata)
    if info.get("name") != "codesearch":
        return None
    manifest = package / "lrta-patches.json"
    recorded = read_json(manifest) if manifest.exists() else None
    files = {relative: file_hash(package / relative) for relative in PATCHES}
    if recorded and (
        recorded.get("patch_level") != PATCH_LEVEL
        or recorded.get("files") != files
        or files != PATCHED_HASHES
    ):
        raise AgentError("codesearch_patch_conflict", "Installed CodeSearch patch files changed")
    return {
        "version": info["version"],
        "patch_level": recorded["patch_level"] if recorded else None,
        "files": files,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Apply reviewed fixes to installed CodeSearch")
    parser.add_argument("package", type=Path)
    print(json.dumps(apply_patches(parser.parse_args().package), indent=2))
