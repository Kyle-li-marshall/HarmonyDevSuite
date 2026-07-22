/** Stage 4: 结构化对齐打分 */

import { makeStructuralSignals } from "./models.js";
import {
  chainMatchesOrderedSubsequence,
  modelStatedChainForStage2,
} from "./stage2.js";

const _NORM_RE = /\s+/g;
const _HARMONY_PATTERNS = [
  /(lexicalenv|lexical|env|闭包|closure)/i,
  /(napi_ref|napi|native|handle|句柄)/i,
  /(eventhub|event|hub|listener|订阅|监听)/i,
  /(static|全局|singleton|单例)/i,
  /(setinterval|settimeout|timer|计时器|未clear)/i,
  /(ability|context|page|component|abouttoappear|lifecycle)/i,
];
const _ROOT_CAUSE_RE = /(持有|未释放|忘记释放|长期持有|root cause|根因)/i;
const _CLAIM_GLOBAL_RE =
  /(静态|全局|singleton|单例)\s*(持有|listener|监听|引用)?|全局\s*(listener|监听|持有)/i;
const _CLAIM_WEAK_RE = /(弱引用|weakref|WeakRef|weak\s*ref)/i;
const _CLAIM_SHORT_LIVED_RE = /(局部变量|栈上|短生命周期|临时\s*对象|函数内\s*局部)/i;
const _MECH_RE = /(订阅|监听|释放|取消订阅|remove|off|unregister|clearInterval|clearTimeout|解绑)/i;
const _LIFECYCLE_RE =
  /(onDestroy|aboutToDisappear|aboutToHide|onPageHide|onBackground|组件销毁)/i;

/** @param {string} s */
function norm(s) {
  if (!s) return "";
  return s.replace(_NORM_RE, "").trim().toLowerCase();
}

/** @param {string} a @param {string} b */
function fuzzyMatch(a, b) {
  const na = norm(a);
  const nb = norm(b);
  if (!na || !nb) return false;
  if (na === nb) return true;
  if (na.includes(nb) || nb.includes(na)) return true;
  const aLast = na.split(".").pop() || "";
  const bLast = nb.split(".").pop() || "";
  return aLast === bLast;
}

/**
 * @param {import('./models.js').ModelPathInput} inp
 * @param {import('./models.js').BatchReference} batchRef
 * @param {string[]} modelChain
 */
export function computeFidelityToInput(inp, batchRef, modelChain) {
  if (!modelChain.length && !inp.claimed_leak_object) return 0.3;

  let score = 0;
  const leakId = batchRef.leak_object_id || "";
  const simpleLeak = leakId
    ? leakId.split("#")[0].split(".").pop().toLowerCase()
    : "";

  if (inp.claimed_leak_object && fuzzyMatch(inp.claimed_leak_object, leakId)) {
    score += 0.4;
  } else if (
    modelChain.some(
      (node) =>
        fuzzyMatch(node, leakId) || fuzzyMatch(node, simpleLeak),
    )
  ) {
    score += 0.4;
  }

  if (modelChain.length && batchRef.snapshot_chain.length) {
    if (chainMatchesOrderedSubsequence(modelChain, batchRef.snapshot_chain)) {
      score += 0.2;
    } else {
      const matches = modelChain.filter((c) =>
        batchRef.snapshot_chain.some((s) => fuzzyMatch(c, s)),
      ).length;
      if (matches > 0) {
        score += 0.3;
      } else {
        score += 0.15 * (matches / Math.max(modelChain.length, 1));
      }
    }
  }

  return Math.min(1, score);
}

/**
 * @param {import('./models.js').ModelPathInput} inp
 * @param {import('./models.js').BatchReference} batchRef
 * @param {string[]} modelChain
 */
export function computeGcProximity(inp, batchRef, modelChain) {
  let claimed = (inp.claimed_leak_object || "").trim();
  if (!claimed && modelChain.length) {
    claimed = modelChain[modelChain.length - 1] || "";
  }

  if (!claimed) return 0.45;

  const snap = batchRef.snapshot_chain || [];

  if (snap.some((node) => fuzzyMatch(claimed, node))) return 0.88;

  for (const node of modelChain) {
    if (snap.some((s) => fuzzyMatch(node, s))) return 0.78;
  }

  const claimedLower = norm(claimed);
  const harmonyRootPatterns = new Set([
    "event",
    "ability",
    "hub",
    "global",
    "static",
    "napi",
    "lexical",
    "timer",
    "listener",
    "root",
  ]);

  const upstreamPatterns = /(context|container|registry|manager|controller|handler)/i;
  if (upstreamPatterns.test(claimedLower)) {
    return 0.82;
  }

  if ([...harmonyRootPatterns].some((p) => claimedLower.includes(p))) {
    return 0.75;
  }

  if (modelChain.length && modelChain.length <= 5) return 0.62;

  return 0.45;
}

/**
 * @param {import('./models.js').ModelPathInput} inp
 * @param {string} modelText
 */
/** @param {import('./models.js').BatchReference} batchRef */
function snapshotJoinedNorm(batchRef) {
  return norm((batchRef.snapshot_chain || []).join(" "));
}

/** @param {string[]} snapshotChain */
function chainMentionsLexical(snapshotChain) {
  for (const n of snapshotChain) {
    const ln = norm(n);
    if (ln.includes("lexical") || (n && (n.includes("闭包") || /closure/i.test(n)))) {
      return true;
    }
  }
  return false;
}

/**
 * @param {import('./models.js').ModelPathInput} inp
 * @param {import('./models.js').BatchReference} batchRef
 * @param {string[]} modelChain
 * @param {string} text
 */
export function computeContradictionHarm(inp, batchRef, modelChain, text) {
  const t = text || inp.model_text || "";
  let harm = 1.0;
  const snapNorm = snapshotJoinedNorm(batchRef);

  if (_CLAIM_GLOBAL_RE.test(t) && chainMentionsLexical(batchRef.snapshot_chain || [])) {
    if (!/(lexical|闭包|closure|env)/i.test(t)) {
      harm -= 0.22;
    }
  }

  const strongHold = /(订阅|监听|listener|定时器|setinterval|settimeout|napi|全局|单例)/i;
  if (_CLAIM_WEAK_RE.test(t) && strongHold.test(t)) {
    harm -= 0.18;
  }

  if (_CLAIM_SHORT_LIVED_RE.test(t)) {
    let claimed = (inp.claimed_leak_object || "").trim();
    if (!claimed && modelChain.length) {
      claimed = modelChain[modelChain.length - 1] || "";
    }
    if (claimed && /(eventhub|全局|static|global)/i.test(claimed)) {
      harm -= 0.2;
    }
  }

  if (/(napi|native\s*handle|句柄)/i.test(t)) {
    if (!snapNorm.includes("napi") && !snapNorm.includes("native") && !snapNorm.includes("句柄")) {
      harm -= 0.12;
    }
  }

  return Math.max(0.35, harm);
}

/**
 * @param {import('./models.js').ModelPathInput} inp
 * @param {import('./models.js').BatchReference} batchRef
 * @param {string[]} modelChain
 * @param {string} text
 */
export function computeSpecificityScore(inp, batchRef, modelChain, text) {
  const t = text || inp.model_text || "";
  let score = 0.38;
  const snap = (batchRef.snapshot_chain || []).filter((s) => String(s).trim());

  let hitNodes = 0;
  for (const node of snap) {
    const simple = node.split("#")[0].split(".").pop() || "";
    if (simple.length < 2) continue;
    if ((t.includes(simple) || t.includes(node)) && _MECH_RE.test(t)) {
      hitNodes += 1;
    }
  }
  if (snap.length) {
    const denom = Math.max(2, Math.floor(snap.length / 2) + 1);
    score += 0.22 * Math.min(1, hitNodes / denom);
  }

  if (_LIFECYCLE_RE.test(t) && _MECH_RE.test(t)) {
    score += 0.18;
  }

  if (inp.claimed_file_paths?.length) {
    score += 0.12;
  } else if (/\.ets\b/i.test(t)) {
    score += 0.03;
  }

  if (modelChain.length && chainMatchesOrderedSubsequence(modelChain, batchRef.snapshot_chain || [])) {
    score += 0.1;
  }

  return Math.min(1, score);
}

/** @param {string} text */
function pascalSymbolsInText(text) {
  if (!text) return [];
  const re = /\b([A-Z][A-Za-z0-9]{1,63})\b/g;
  const out = [];
  let m;
  while ((m = re.exec(text))) out.push(m[1]);
  return [...new Set(out)].slice(0, 48);
}

/**
 * @param {import('./models.js').ModelPathInput} inp
 * @param {import('./models.js').BatchReference} batchRef
 * @param {string} text
 */
export function computeFixAnchorConsistency(inp, batchRef, text) {
  const t = text || inp.model_text || "";
  const symbols = pascalSymbolsInText(t);
  const snap = (batchRef.snapshot_chain || []).filter(Boolean);
  const leakId = batchRef.leak_object_id || "";

  if (!symbols.length || (!snap.length && !leakId)) return 0.5;

  for (const sym of symbols) {
    if (fuzzyMatch(sym, leakId)) return 0.85;
    for (const node of snap) {
      const simple = node.split("#")[0].split(".").pop() || "";
      if (fuzzyMatch(sym, node) || fuzzyMatch(sym, simple)) {
        return 0.85;
      }
    }
  }
  return 0.35;
}

/** @param {import('./models.js').BatchReference} batchRef */
export function computeInputQualityFactor(batchRef) {
  let q = 1.0;
  if (batchRef.projectPath == null) q *= 0.93;
  return Math.max(0.62, q);
}

export function computeHarmonyRuleMatch(inp, modelText) {
  const textLower = (modelText || inp.model_text || "").toLowerCase();
  let matches = 0;
  for (const pat of _HARMONY_PATTERNS) {
    pat.lastIndex = 0;
    if (pat.exec(textLower)) matches += 1;
  }
  let score = matches / _HARMONY_PATTERNS.length;
  _ROOT_CAUSE_RE.lastIndex = 0;
  if (_ROOT_CAUSE_RE.exec(textLower)) {
    score = Math.min(1, score + 0.3);
  }
  return Math.min(1, score);
}

/**
 * @param {import('./models.js').ModelPathInput} inp
 * @param {import('./models.js').BatchReference} batchRef
 * @param {string[]|null|undefined} modelChain
 */
export function runStage4(inp, batchRef, modelChain) {
  let chain = modelChain || inp.claimed_chain || [];
  if (!chain.length) {
    chain = modelStatedChainForStage2(inp);
  }

  const text = inp.model_text || "";
  const fid = computeFidelityToInput(inp, batchRef, chain);
  const prox = computeGcProximity(inp, batchRef, chain);
  const rule = computeHarmonyRuleMatch(inp, text);
  const conH = computeContradictionHarm(inp, batchRef, chain, text);
  const spec = computeSpecificityScore(inp, batchRef, chain, text);
  const fixAnchor = computeFixAnchorConsistency(inp, batchRef, text);
  const multi = 1.0;
  const iq = computeInputQualityFactor(batchRef);
  const consistency = 1.0;

  return makeStructuralSignals({
    fidelity_to_input: fid,
    gc_proximity_score: prox,
    harmony_rule_match: rule,
    consistency_across_paths: consistency,
    contradiction_harm: conH,
    specificity_score: spec,
    fix_anchor_consistency: fixAnchor,
    multi_chain_coherence: multi,
    input_quality_factor: iq,
  });
}
