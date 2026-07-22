/** 阶段1：过程约束校验（轻量过滤）——四项满足任意一项即通过。 */

import {
  makeStage1Signals,
} from "./models.js";

const _CODE_PATH = new RegExp(
  String.raw`\b([\w./\\-]+\.(?:ets|ts|tsx|js|mjs|cpp|c|h))\b`,
  "m",
);
const _LINE_HINT = /(?:行|line)\s*[:：]?\s*\d+|:\d+\s*$/i;
const _CODE_ANCHOR = new RegExp(
  String.raw`(?:^|[\s，。；\n])(?:` +
    String.raw`[\w.\`'"\u300c\u300d]+\s*(?:类|组件|节点|方法|函数|页面|struct)` +
    String.raw`|(?:类|组件|节点|方法|函数|页面)\s*[\`'\u300c]?\s*[\w.]+` +
    String.raw`|(?:在|于)\s*[\w.\`'"\u300c\u300d]+\s*(?:的\s*)?(?:类|组件|节点|方法|页面)` +
    String.raw`|\b(?:class|struct|@Component|@Entry)\s+[\w.]+` +
    String.raw`|(?:生命周期|aboutToAppear|aboutToDisappear|onPageShow|onPageHide)\b` +
    String.raw`)`,
  "im",
);
const _HARMONY_LEAK_PATTERN = new RegExp(
  String.raw`(?:` +
    String.raw`全局(?:变量|持有)?|静态(?:变量|持有)?|闭包|LexicalEnv|` +
    String.raw`napi|native|Native|napi_ref|` +
    String.raw`计时器|定时器|Timer|setInterval|setTimeout|clearInterval|clearTimeout|` +
    String.raw`事件订阅|订阅|监听器|listener|Listener|eventHub|EventHub|` +
    String.raw`跨线程|子线程|多线程|(?:ui|主)\s*线程|Worker|TaskPool|` +
    String.raw`弱引用|WeakRef|` +
    String.raw`内存泄漏|泄漏模式|引用链` +
    String.raw`)`,
  "i",
);
const _ROOT_CAUSE_LOGIC = new RegExp(
  String.raw`(?:` +
    String.raw`根因|原因(?:在于|是|分析)?|是因为|由于|导致|因此|从而|` +
    String.raw`从.+?看|存在.+?泄漏|分析.{0,120}泄漏|` +
    String.raw`(?:长期|一直|持续)?持有|未释放|无法释放|忘记(?:释放|清理)|` +
    String.raw`造成\s*(?:内存)?泄漏` +
    String.raw`)`,
  "is",
);

/** @type {Map<string, string[]>} */
const _identityTokenCache = new Map();
const _IDENTITY_CACHE_MAX = 128;

function _cacheSet(map, key, val) {
  if (map.size >= _IDENTITY_CACHE_MAX) {
    const first = map.keys().next().value;
    map.delete(first);
  }
  map.set(key, val);
}

/**
 * @param {string} label
 * @returns {string[]}
 */
function identityTokensFromLabel(label) {
  const s0 = (label || "").trim();
  if (!s0) return [];
  if (_identityTokenCache.has(s0)) {
    return _identityTokenCache.get(s0);
  }
  let s = s0.split("#")[0];
  const out = new Set();
  out.add(s.toLowerCase());
  const main = s.replace(/\\/g, "/").split("/").pop() || "";
  if (main.includes(".")) {
    out.add(main.split(".").pop().toLowerCase());
  } else {
    out.add(main.toLowerCase());
  }
  const arr = [...out].filter((x) => x.length >= 2);
  _cacheSet(_identityTokenCache, s0, arr);
  return arr;
}

/**
 * @param {string} modelOutput
 * @param {readonly string[]} labels
 */
export function containsAny(modelOutput, labels) {
  if (!labels || labels.length === 0) return false;
  const text = (modelOutput || "").toLowerCase();
  for (const label of labels) {
    if (!(label || "").trim()) continue;
    for (const t of identityTokensFromLabel(label)) {
      if (t && text.includes(t)) return true;
    }
    const stem = label.split("#")[0].trim().toLowerCase();
    if (stem.length >= 2 && text.includes(stem)) return true;
  }
  return false;
}

/** @param {string} modelOutput */
export function hasCodeLocation(modelOutput) {
  const text = modelOutput || "";
  return Boolean(
    _CODE_PATH.exec(text) || _LINE_HINT.exec(text) || _CODE_ANCHOR.exec(text),
  );
}

/**
 * @param {string} modelOutput
 * @param {RegExp|RegExp[]|null|undefined} harmonyPatterns
 */
export function matchesAnyPattern(modelOutput, harmonyPatterns) {
  const text = modelOutput || "";
  if (harmonyPatterns == null) {
    return Boolean(_HARMONY_LEAK_PATTERN.exec(text));
  }
  if (harmonyPatterns instanceof RegExp) {
    return Boolean(harmonyPatterns.exec(text));
  }
  for (const p of harmonyPatterns) {
    if (p.exec(text)) return true;
  }
  return false;
}

/** @param {string} modelOutput */
export function hasRootCauseReason(modelOutput) {
  return Boolean(_ROOT_CAUSE_LOGIC.exec(modelOutput || ""));
}

/**
 * @param {string} modelOutput
 * @param {string} leakObject
 * @param {string[]|null|undefined} shortestChain
 * @param {RegExp|RegExp[]|null|undefined} harmonyPatterns
 * @param {string|null|undefined} stackKey 与 `leak_object_id` 并列的栈键，阶段1「泄漏对象」任一对齐即可
 */
export function checkProcessConstraint(
  modelOutput,
  leakObject,
  shortestChain,
  harmonyPatterns,
  stackKey,
) {
  const ids = [leakObject, stackKey].filter(
    (s) => String(s || "").trim() !== "",
  );
  const labels = [...ids, ...(shortestChain || [])];
  const cond1 = containsAny(modelOutput, labels);
  const cond2 = hasCodeLocation(modelOutput);
  const cond3 = matchesAnyPattern(modelOutput, harmonyPatterns);
  const cond4 = hasRootCauseReason(modelOutput);
  return makeStage1Signals({
    around_leak_or_chain: cond1,
    has_code_location: cond2,
    matches_harmony_leak_pattern: cond3,
    has_root_cause_logic: cond4,
  });
}

/**
 * @param {string} modelText
 * @param {string} leakObjectId
 * @param {string[]|null|undefined} snapshotChain
 * @param {string|null|undefined} stackKey
 */
export function runStage1(modelText, leakObjectId, snapshotChain, stackKey) {
  return checkProcessConstraint(
    modelText,
    leakObjectId,
    snapshotChain,
    null,
    stackKey,
  );
}

/** @param {import('./models.js').Stage1Signals} sig */
export function stage1ToDetail(sig) {
  return {
    around_leak_or_chain: sig.around_leak_or_chain,
    has_code_location: sig.has_code_location,
    matches_harmony_leak_pattern: sig.matches_harmony_leak_pattern,
    has_root_cause_logic: sig.has_root_cause_logic,
  };
}
