/** 阶段2：结果反向校验 */

import fs from "node:fs";
import path from "node:path";

import { makeStage2Signals } from "./models.js";

const _CHAIN_SPLIT = /\s*(?:->|→|=>)\s/;
const _FILE_PATH = new RegExp(
  String.raw`\b([\w./\\-]+\.(?:ets|ts|tsx|js|mjs|cpp|c|h))\b`,
  "m",
);
const _SRC_EXTS = new Set([".ets", ".ts", ".tsx"]);
const _MAX_SOURCE_SCAN_FILES = 800;

const _LEAK_SOURCE_RE = new RegExp(
  String.raw`(单例|singleton|全局(?:单例|静态|监听)?|全局\s+listener|全局\s+Listener|` +
    String.raw`事件中心|EventHub|Emitter|监听器|listener|订阅|` +
    String.raw`定时器|timer|setInterval|setTimeout|clearInterval|` +
    String.raw`Native|napi|句柄|NativeHandle|native\s*handle|\bnapi_\w+)`,
  "i",
);
const _LIFECYCLE_RE = new RegExp(
  String.raw`\b(aboutToAppear|aboutToDisappear|onPageShow|onPageHide|onBackPress|` +
    String.raw`onShown|onHidden|build|onAttach|onDetach|updateDirtyNodes)\b`,
  "g",
);

/** @type {Map<string, string[]>} */
const _sourceFilesCache = new Map();
const _SOURCE_CACHE_MAX = 64;

function _cacheSetLimited(map, key, val, maxSize) {
  if (map.size >= maxSize) {
    const first = map.keys().next().value;
    map.delete(first);
  }
  map.set(key, val);
}

/**
 * @param {string} hint
 */
function simpleSymbolFromLeakHint(hint) {
  let s = (hint || "").trim();
  if (!s) return "";
  s = s.split("#", 1)[0].trim();
  s = s.replace(/\\/g, "/").split("/").pop() || "";
  if (s.includes(".")) return s.split(".").pop().trim();
  return s;
}

/**
 * @param {import('./models.js').ModelPathInput} inp
 */
export function modelStatedChainForStage2(inp) {
  if (inp.claimed_chain && inp.claimed_chain.length) {
    return inp.claimed_chain.slice(0, 64);
  }
  const fromText = extractChainFromText(inp.model_text);
  if (fromText.length) return fromText;
  return [];
}

/** @param {import('./models.js').ModelPathInput} inp */
export function resolveChainForStage2(inp) {
  return modelStatedChainForStage2(inp);
}

/** @param {string} s */
function norm(s) {
  if (!s) return "";
  return s.replace(/\s+/g, "").trim().toLowerCase();
}

/** @param {string} claimed @param {string} snapshotNode */
function fuzzyNodeMatch(claimed, snapshotNode) {
  const a = norm(claimed);
  const b = norm(snapshotNode);
  if (!a || !b) return false;
  return a === b || a.includes(b) || b.includes(a);
}

/**
 * @param {string[]} claimed
 * @param {string[]} snapshot
 */
export function chainMatchesOrderedSubsequence(claimed, snapshot) {
  if (!claimed.length || !snapshot.length) return false;
  let j = 0;
  for (const snap of snapshot) {
    if (j >= claimed.length) break;
    if (fuzzyNodeMatch(claimed[j], snap)) j += 1;
  }
  return j === claimed.length;
}

/** @param {string} text */
export function extractChainFromText(text) {
  if (!text) return [];
  const lines = text.split(/\r?\n/);
  for (const line of lines) {
    if (line.includes("->") || line.includes("→") || line.includes("=>")) {
      const parts = line.split(_CHAIN_SPLIT).map((p) => p.trim()).filter(Boolean);
      if (parts.length >= 2) return parts.slice(0, 64);
    }
  }
  const m = text.split(_CHAIN_SPLIT).map((x) => x.trim()).filter(Boolean);
  if (m.length >= 2) return m.slice(0, 64);
  return [];
}

/** @param {string} text */
export function extractFilePathsFromText(text) {
  const found = (text || "").match(_FILE_PATH);
  if (!found) return [];
  return [...new Set(found)];
}

/**
 * @param {string} rel
 * @param {string|null|undefined} projectPath
 */
function resolveExists(rel, projectPath) {
  try {
    const p = path.resolve(rel);
    if (path.isAbsolute(rel) && fs.existsSync(p) && fs.statSync(p).isFile()) {
      return true;
    }
  } catch {
    return false;
  }
  if (!projectPath) return false;
  const cand = path.resolve(projectPath, rel);
  try {
    return fs.existsSync(cand) && fs.statSync(cand).isFile();
  } catch {
    return false;
  }
}

/**
 * @param {string[]} paths
 * @param {string|null|undefined} projectPath
 */
export function codeReferencesExist(paths, projectPath) {
  if (!paths.length) return false;
  return paths.every((p) => resolveExists(p, projectPath || null));
}

/** @param {string} text */
function pascalAndCustomSymbols(text) {
  if (!text) return [];
  const re = /\b([A-Z][A-Za-z0-9]{1,63})\b/g;
  const out = [];
  let m;
  while ((m = re.exec(text))) {
    out.push(m[1]);
  }
  return [...new Set(out)].slice(0, 48);
}

/** @param {string} text */
function lifecycleSymbolsInText(text) {
  const out = [];
  const re = new RegExp(_LIFECYCLE_RE.source, "g");
  let m;
  while ((m = re.exec(text || ""))) {
    out.push(m[1]);
  }
  return [...new Set(out)];
}

/**
 * @param {string} root
 * @param {number} maxFiles
 */
function getSourceFiles(root, maxFiles = _MAX_SOURCE_SCAN_FILES) {
  const key = path.resolve(root);
  if (_sourceFilesCache.has(key)) {
    return _sourceFilesCache.get(key);
  }
  /** @type {string[]} */
  const files = [];

  function walk(dir) {
    if (files.length >= maxFiles) return;
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const e of entries) {
      if (files.length >= maxFiles) return;
      const full = path.join(dir, e.name);
      if (e.isDirectory()) {
        const base = e.name.toLowerCase();
        if (base === "node_modules" || base === "dist") continue;
        walk(full);
      } else if (e.isFile()) {
        const ext = path.extname(e.name).toLowerCase();
        if (_SRC_EXTS.has(ext)) {
          files.push(full);
        }
      }
    }
  }

  walk(key);
  _cacheSetLimited(_sourceFilesCache, key, files, _SOURCE_CACHE_MAX);
  return files;
}

/**
 * @param {string} symbol
 * @param {string} root
 */
function symbolOrMethodInSourceTree(symbol, root) {
  if (symbol.length < 2) return false;
  const escaped = symbol.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const pat = new RegExp(String.raw`\b${escaped}\b`);
  const sourceFiles = getSourceFiles(root);
  for (const p of sourceFiles) {
    try {
      const t = fs.readFileSync(p, { encoding: "utf8" });
      if (pat.exec(t)) return true;
    } catch {
      continue;
    }
  }
  return false;
}

/**
 * @param {string[]} paths
 * @param {string|null|undefined} projectPath
 * @param {string} modelText
 */
export function codeOrNodeAnchorsExist(paths, projectPath, modelText) {
  const root = projectPath ? path.resolve(String(projectPath)) : null;
  const text = modelText || "";

  if (paths && paths.length) {
    return codeReferencesExist(paths, root);
  }

  if (!root) return false;
  try {
    if (!fs.statSync(root).isDirectory()) return false;
  } catch {
    return false;
  }

  for (const sym of lifecycleSymbolsInText(text)) {
    if (symbolOrMethodInSourceTree(sym, root)) return true;
  }
  for (const sym of pascalAndCustomSymbols(text)) {
    if (sym === "Native" || sym === "Handle") continue;
    if (symbolOrMethodInSourceTree(sym, root)) return true;
  }
  return false;
}

/**
 * @param {import('./models.js').ModelPathInput} inp
 * @param {import('./models.js').BatchReference} batchRef
 * @param {string[]} modelChain
 */
export function rootCauseObjectPlausible(inp, batchRef, modelChain) {
  const text = inp.model_text || "";
  if (_LEAK_SOURCE_RE.exec(text)) return true;

  const snap = batchRef.snapshot_chain.filter((s) => String(s).trim());
  if (!snap.length) return false;

  /** @type {string[]} */
  const candidates = [];
  if (inp.claimed_leak_object && String(inp.claimed_leak_object).trim()) {
    candidates.push(String(inp.claimed_leak_object).trim());
  }
  candidates.push(...modelChain);

  const seen = new Set();
  for (const raw of candidates) {
    const key = norm(raw);
    if (!key || seen.has(key)) continue;
    seen.add(key);
    const simple = simpleSymbolFromLeakHint(raw);
    for (const node of snap) {
      if (
        fuzzyNodeMatch(raw, node) ||
        (simple && fuzzyNodeMatch(simple, node))
      ) {
        return true;
      }
    }
  }

  return false;
}

/**
 * @param {import('./models.js').ModelPathInput} inp
 * @param {import('./models.js').BatchReference} batchRef
 */
export function runStage2(inp, batchRef) {
  const modelChain = modelStatedChainForStage2(inp);
  const snap = [...batchRef.snapshot_chain];

  const cOk = chainMatchesOrderedSubsequence(modelChain, snap);

  const files = inp.claimed_file_paths?.length
    ? [...inp.claimed_file_paths]
    : extractFilePathsFromText(inp.model_text);
  const fOk = codeOrNodeAnchorsExist(
    files,
    batchRef.projectPath || null,
    inp.model_text,
  );

  const rOk = rootCauseObjectPlausible(inp, batchRef, modelChain);

  return makeStage2Signals({
    chain_logically_consistent_with_snapshot: cOk,
    code_or_node_anchors_exist: fOk,
    root_cause_object_plausible: rOk,
  });
}

/**
 * @param {import('./models.js').Stage2Signals} sig
 * @param {{ resolved_chain: string[], resolved_files: string[] }} opts
 */
export function stage2ToDetail(sig, opts) {
  return {
    chain_logically_consistent_with_snapshot:
      sig.chain_logically_consistent_with_snapshot,
    code_or_node_anchors_exist: sig.code_or_node_anchors_exist,
    root_cause_object_plausible: sig.root_cause_object_plausible,
    resolved_chain: opts.resolved_chain,
    resolved_files: opts.resolved_files,
  };
}
