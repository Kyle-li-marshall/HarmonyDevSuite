import path from "node:path";

import { makeBatchReference, makeModelPathInput } from "./models.js";

const KNOWN_PATH_KEYS = new Set([
  "path_id",
  "model_text",
  "logprob_stability",
  "context_label",
  "claimed_chain",
  "claimed_file_paths",
  "claimed_leak_object",
  "root_cause_qualified",
  "surface_only",
  "upstream_holder_identified",
  "lifecycle_break_identified",
  "cross_layer_attribution_limited",
  "root_cause_notes",
]);

/**
 * @param {string|null|undefined} raw
 * @param {string|null} [baseDir]
 */
function resolveProjectRoot(raw, baseDir = null) {
  if (raw == null || String(raw).trim() === "") return null;
  const s = String(raw);
  const p =
    baseDir && !path.isAbsolute(s)
      ? path.resolve(baseDir, s)
      : path.resolve(s);
  return p;
}

/**
 * 从 **batch 顶层** 解析 `BatchReference`：工程根路径来自 **`processedChains[0].projectPath`**；**`stack_key` / `leak_object_id` / `processedChains`** 同列于 batch 根对象。
 *
 * @param {Record<string, unknown>} d
 * @param {string|null} [baseDir]
 */
export function batchReferenceFromDict(d, baseDir = null) {
  const first =
    Array.isArray(d.processedChains) &&
    d.processedChains[0] &&
    typeof d.processedChains[0] === "object"
      ? /** @type {{ projectPath?: unknown }} */ (d.processedChains[0])
      : null;
  const raw =
    first && first.projectPath != null && String(first.projectPath).trim() !== ""
      ? String(first.projectPath)
      : null;
  const root = resolveProjectRoot(raw, baseDir);

  return makeBatchReference({
    processedChains: d.processedChains,
    snapshot_chain: d.snapshot_chain,
    leak_object_id: d.leak_object_id,
    projectPath: root,
    stack_key: d.stack_key,
  });
}

/**
 * @param {Record<string, unknown>} d
 */
export function modelPathFromDict(d) {
  /** @type {Record<string, unknown>} */
  const extra = {};
  for (const [k, v] of Object.entries(d)) {
    if (!KNOWN_PATH_KEYS.has(k)) extra[k] = v;
  }
  return makeModelPathInput({
    path_id: d.path_id,
    model_text: d.model_text,
    logprob_stability: d.logprob_stability,
    context_label: d.context_label,
    claimed_chain: d.claimed_chain,
    claimed_file_paths: d.claimed_file_paths,
    claimed_leak_object: d.claimed_leak_object,
    root_cause_qualified: d.root_cause_qualified,
    surface_only: d.surface_only,
    upstream_holder_identified: d.upstream_holder_identified,
    lifecycle_break_identified: d.lifecycle_break_identified,
    cross_layer_attribution_limited: d.cross_layer_attribution_limited,
    root_cause_notes: d.root_cause_notes,
    extra,
  });
}
