import { clampLogprobStability } from "./stage3.js";
import { stage2Score01 } from "./models.js";

export const WEIGHT_STAGE2 = 0.35;
export const WEIGHT_STRUCTURAL = 0.35;
export const WEIGHT_LOGPROB = 0.2;
export const WEIGHT_STAGE1 = 0.1;

export const THRESHOLD_MEDIUM = 0.5;
export const THRESHOLD_HIGH = 0.7;

/** @param {number} x */
function clamp01(x) {
  return Math.max(0, Math.min(1, x));
}

/**
 * @param {import('./models.js').StructuralSignals} structural
 */
export function structuralComposite(structural) {
  const s = structural;
  const core =
    0.35 * s.fidelity_to_input +
    0.35 * s.gc_proximity_score +
    0.15 * s.harmony_rule_match +
    0.15 * (s.fix_anchor_consistency ?? 0.5);
  const specBoost = (s.specificity_score - 0.45) * 0.12;
  const mid = clamp01(core + specBoost);
  const deduct =
    (1 - s.contradiction_harm) * 0.36 +
    (1 - s.multi_chain_coherence) * 0.2 +
    (1 - s.input_quality_factor) * 0.14;
  return clamp01(mid - deduct);
}

/**
 * @param {number} confidence
 * @param {import('./models.js').Band} band
 * @param {import('./models.js').StructuralSignals} structural
 */
export function confidenceInterpretationHint(confidence, band, structural) {
  const parts = [];
  if (band === "unreliable") {
    parts.push("结构对齐与一致性信号偏弱；不应等同于归因错误。");
  } else if (band === "medium") {
    parts.push("与快照/规则/输入有一定对齐；仍可能为常见模式词或局部最优叙事。");
  } else {
    parts.push("对齐度较高，但仍为启发式分数，未经跨项目校准。");
  }
  if (structural.contradiction_harm < 0.82) {
    parts.push("检测到与链特征可能矛盾的表述，已降权。");
  }
  if (structural.multi_chain_coherence < 0.85) {
    parts.push("存在竞争引用链时未充分说明为何关注当前链，已保守降权。");
  }
  if (structural.input_quality_factor < 0.92) {
    parts.push("输入侧缺少 GC Roots 或源码根等，分数已整体保守。");
  }
  parts.push(`原始分 ${confidence.toFixed(2)}（未做通过率校准）。`);
  return parts.join(" ");
}

/** @param {number} confidence */
export function bandFromConfidence(confidence) {
  if (confidence < THRESHOLD_MEDIUM) return "unreliable";
  if (confidence < THRESHOLD_HIGH) return "medium";
  return "high";
}

/**
 * @param {import('./models.js').Stage2Signals} stage2
 * @param {import('./models.js').StructuralSignals} structural
 * @param {number} logprobStability
 */
export function blendScores(stage2, structural, logprobStability) {
  const stage1Value = 1.0;
  const stage2Value = stage2Score01(stage2);
  const structValue = structuralComposite(structural);
  const logprob = clampLogprobStability(logprobStability);

  const confidence = clampLogprobStability(
    WEIGHT_STAGE2 * stage2Value +
      WEIGHT_STRUCTURAL * structValue +
      WEIGHT_LOGPROB * logprob +
      WEIGHT_STAGE1 * stage1Value,
  );

  return {
    confidence,
    stage1Value,
    stage2Value,
    structValue,
    band: bandFromConfidence(confidence),
  };
}

/** @param {import('./models.js').ScoredPath} s */
export function scoredPathToDict(s) {
  return {
    path_id: s.path_id,
    confidence: s.confidence,
    band: s.band,
    discard_reason: s.discard_reason,
    root_cause_qualified: s.root_cause_qualified,
    surface_only: s.surface_only,
    upstream_holder_identified: s.upstream_holder_identified,
    lifecycle_break_identified: s.lifecycle_break_identified,
    cross_layer_attribution_limited: s.cross_layer_attribution_limited,
    root_cause_notes: s.root_cause_notes,
  };
}

/** @param {import('./models.js').RankedOutput} out */
export function rankedOutputToDict(out) {
  return {
    ranked: out.ranked.map(scoredPathToDict),
    discarded: out.discarded.map(scoredPathToDict),
  };
}
