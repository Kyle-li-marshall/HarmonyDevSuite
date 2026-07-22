/** @typedef {'unreliable'|'medium'|'high'} Band */
/**
 * Batch 侧用于对齐打分的锚点（快照链、泄漏对象、工程根、stack_key），非语义「标准答案」。
 * @typedef {Object} BatchReference
 * @property {string[]} snapshot_chain
 * @property {string} leak_object_id
 * @property {string|null} projectPath
 * @property {string} stack_key
 */

/**
 * 从阶段一单条 `processedChains` 项提取与快照对齐的有序节点名列表（`chain[].node`）。
 * @param {unknown} entry
 * @returns {string[]}
 */
export function snapshotNodesFromProcessedChainEntry(entry) {
  if (!entry || typeof entry !== "object") return [];
  const chain = /** @type {{ chain?: unknown }} */ (entry).chain;
  if (!Array.isArray(chain)) return [];
  return chain.map((n) => {
    if (n && typeof n === "object" && "node" in n) {
      return String(/** @type {{ node?: unknown }} */ (n).node ?? "");
    }
    return "";
  });
}

/**
 * @param {unknown} lo
 * @returns {string}
 */
function leakObjectIdFromLeakObject(lo) {
  if (!lo || typeof lo !== "object") return "";
  const o = /** @type {{ className?: unknown }} */ (lo);
  const cn = o.className != null ? String(o.className) : "";
  return cn;
}

/**
 * @param {object} o
 * @returns {import('./models.js').BatchReference}
 */
export function makeBatchReference(o) {
  const fromProcessed =
    Array.isArray(o.processedChains) && o.processedChains.length > 0
      ? snapshotNodesFromProcessedChainEntry(o.processedChains[0])
      : [];
  const legacySnap = (o.snapshot_chain || []).map(String);
  const snapshot_chain =
    fromProcessed.length > 0 ? fromProcessed : legacySnap;

  const firstLo =
    Array.isArray(o.processedChains) &&
    o.processedChains[0] &&
    typeof o.processedChains[0] === "object"
      ? /** @type {{ leakObject?: unknown }} */ (o.processedChains[0])
          .leakObject
      : undefined;
  const idFromLo = leakObjectIdFromLeakObject(firstLo);
  const leak_object_id = String(
    o.leak_object_id != null && String(o.leak_object_id).trim() !== ""
      ? o.leak_object_id
      : idFromLo,
  );

  return {
    snapshot_chain,
    leak_object_id,
    projectPath: o.projectPath ?? null,
    stack_key: o.stack_key != null ? String(o.stack_key) : "",
  };
}

/**
 * @param {object} o
 * @returns {import('./models.js').ModelPathInput}
 */
export function makeModelPathInput(o) {
  return {
    path_id: String(o.path_id ?? ""),
    model_text: String(o.model_text ?? ""),
    logprob_stability: Number(o.logprob_stability ?? 0),
    context_label: o.context_label ?? null,
    claimed_chain: o.claimed_chain ?? null,
    claimed_file_paths: o.claimed_file_paths ?? null,
    claimed_leak_object: o.claimed_leak_object ?? null,
    root_cause_qualified: o.root_cause_qualified ?? false,
    surface_only: o.surface_only ?? false,
    upstream_holder_identified: o.upstream_holder_identified ?? false,
    lifecycle_break_identified: o.lifecycle_break_identified ?? false,
    cross_layer_attribution_limited: o.cross_layer_attribution_limited ?? false,
    root_cause_notes: o.root_cause_notes ?? null,
    extra: o.extra && typeof o.extra === "object" ? { ...o.extra } : {},
  };
}

/**
 * @returns {import('./models.js').Stage1Signals}
 */
export function makeStage1Signals(partial = {}) {
  return {
    around_leak_or_chain: Boolean(partial.around_leak_or_chain),
    has_code_location: Boolean(partial.has_code_location),
    matches_harmony_leak_pattern: Boolean(partial.matches_harmony_leak_pattern),
    has_root_cause_logic: Boolean(partial.has_root_cause_logic),
  };
}

/** @param {import('./models.js').Stage1Signals} sig */
export function passesStage1(sig) {
  return (
    sig.around_leak_or_chain ||
    sig.has_code_location ||
    sig.matches_harmony_leak_pattern ||
    sig.has_root_cause_logic
  );
}

/**
 * @returns {import('./models.js').Stage2Signals}
 */
export function makeStage2Signals(partial = {}) {
  return {
    chain_logically_consistent_with_snapshot: Boolean(
      partial.chain_logically_consistent_with_snapshot,
    ),
    code_or_node_anchors_exist: Boolean(partial.code_or_node_anchors_exist),
    root_cause_object_plausible: Boolean(partial.root_cause_object_plausible),
  };
}

/** @param {import('./models.js').Stage2Signals} s */
export function stage2Score01(s) {
  const n =
    (s.chain_logically_consistent_with_snapshot ? 1 : 0) +
    (s.code_or_node_anchors_exist ? 1 : 0) +
    (s.root_cause_object_plausible ? 1 : 0);
  return n / 3.0;
}

/**
 * @returns {import('./models.js').StructuralSignals}
 */
export function makeStructuralSignals(partial = {}) {
  return {
    fidelity_to_input: Number(partial.fidelity_to_input ?? 0),
    gc_proximity_score: Number(partial.gc_proximity_score ?? 0),
    harmony_rule_match: Number(partial.harmony_rule_match ?? 0),
    consistency_across_paths: Number(partial.consistency_across_paths ?? 0),
    contradiction_harm: Number(partial.contradiction_harm ?? 1),
    specificity_score: Number(partial.specificity_score ?? 0.45),
    fix_anchor_consistency: Number(partial.fix_anchor_consistency ?? 0.5),
    multi_chain_coherence: Number(partial.multi_chain_coherence ?? 1),
    input_quality_factor: Number(partial.input_quality_factor ?? 1),
  };
}

/**
 * @returns {import('./models.js').ScoredPath}
 */
export function makeScoredPath(partial) {
  return {
    path_id: String(partial.path_id ?? ""),
    discarded: Boolean(partial.discarded),
    confidence: partial.confidence ?? null,
    band: partial.band ?? null,
    stage1_score: partial.stage1_score ?? null,
    stage2_score: partial.stage2_score ?? null,
    structural_score: partial.structural_score ?? null,
    logprob_stability: Number(partial.logprob_stability ?? 0),
    discard_reason: partial.discard_reason ?? null,
    context_label: partial.context_label ?? null,
    root_cause_qualified: partial.root_cause_qualified ?? false,
    surface_only: partial.surface_only ?? false,
    upstream_holder_identified: partial.upstream_holder_identified ?? false,
    lifecycle_break_identified: partial.lifecycle_break_identified ?? false,
    cross_layer_attribution_limited: partial.cross_layer_attribution_limited ?? false,
    root_cause_notes: partial.root_cause_notes ?? null,
    stage1_detail: partial.stage1_detail ?? null,
    stage2_detail: partial.stage2_detail ?? null,
    structural_detail: partial.structural_detail ?? null,
    extra:
      partial.extra && typeof partial.extra === "object"
        ? { ...partial.extra }
        : {},
  };
}

/**
 * @returns {import('./models.js').RankedOutput}
 */
export function makeRankedOutput(partial) {
  return {
    ranked: partial.ranked || [],
    discarded: partial.discarded || [],
  };
}
