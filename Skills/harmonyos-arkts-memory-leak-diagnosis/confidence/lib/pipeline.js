import {
  makeScoredPath,
  makeRankedOutput,
  passesStage1,
} from "./models.js";
import { blendScores, confidenceInterpretationHint } from "./score.js";
import { runStage1, stage1ToDetail } from "./stage1.js";
import {
  extractFilePathsFromText,
  modelStatedChainForStage2,
  runStage2,
  stage2ToDetail,
} from "./stage2.js";
import { clampLogprobStability } from "./stage3.js";
import { runStage4 } from "./stage4.js";

/**
 * @param {import('./models.js').ModelPathInput} inp
 * @param {import('./models.js').BatchReference} batchRef
 */
export function scorePathFull(inp, batchRef) {
  const s1 = runStage1(
    inp.model_text,
    batchRef.leak_object_id,
    batchRef.snapshot_chain,
    batchRef.stack_key,
  );
  const d1 = stage1ToDetail(s1);

  if (!passesStage1(s1)) {
    return makeScoredPath({
      path_id: inp.path_id,
      discarded: true,
      confidence: null,
      band: null,
      stage1_score: null,
      stage2_score: null,
      structural_score: null,
      logprob_stability: clampLogprobStability(inp.logprob_stability),
      discard_reason: "stage1_no_constraint_satisfied",
      context_label: inp.context_label,
      root_cause_qualified: inp.root_cause_qualified,
      surface_only: inp.surface_only,
      upstream_holder_identified: inp.upstream_holder_identified,
      lifecycle_break_identified: inp.lifecycle_break_identified,
      cross_layer_attribution_limited: inp.cross_layer_attribution_limited,
      root_cause_notes: inp.root_cause_notes,
      stage1_detail: d1,
      stage2_detail: null,
      structural_detail: null,
      extra: { ...inp.extra },
    });
  }

  const s2 = runStage2(inp, batchRef);
  const chainResolved = modelStatedChainForStage2(inp);
  const filesResolved = inp.claimed_file_paths?.length
    ? [...inp.claimed_file_paths]
    : extractFilePathsFromText(inp.model_text);
  const d2 = stage2ToDetail(s2, {
    resolved_chain: chainResolved,
    resolved_files: filesResolved,
  });

  const s4 = runStage4(inp, batchRef, chainResolved);
  const d4 = {
    fidelity_to_input: s4.fidelity_to_input,
    gc_proximity_score: s4.gc_proximity_score,
    harmony_rule_match: s4.harmony_rule_match,
    consistency_across_paths: s4.consistency_across_paths,
    contradiction_harm: s4.contradiction_harm,
    specificity_score: s4.specificity_score,
    multi_chain_coherence: s4.multi_chain_coherence,
    input_quality_factor: s4.input_quality_factor,
  };

  const { confidence, stage1Value, stage2Value, structValue, band } = blendScores(
    s2,
    s4,
    inp.logprob_stability,
  );
  d4.interpretation_hint = confidenceInterpretationHint(
    Number(confidence),
    band,
    s4,
  );
  const logprob = clampLogprobStability(inp.logprob_stability);

  return makeScoredPath({
    path_id: inp.path_id,
    discarded: false,
    confidence,
    band,
    stage1_score: stage1Value,
    stage2_score: stage2Value,
    structural_score: structValue,
    logprob_stability: logprob,
    discard_reason: null,
    context_label: inp.context_label,
    root_cause_qualified: inp.root_cause_qualified,
    surface_only: inp.surface_only,
    upstream_holder_identified: inp.upstream_holder_identified,
    lifecycle_break_identified: inp.lifecycle_break_identified,
    cross_layer_attribution_limited: inp.cross_layer_attribution_limited,
    root_cause_notes: inp.root_cause_notes,
    stage1_detail: d1,
    stage2_detail: d2,
    structural_detail: d4,
    extra: { ...inp.extra },
  });
}

/**
 * @param {Iterable<import('./models.js').ModelPathInput>} inputs
 * @param {import('./models.js').BatchReference} batchRef
 */
export function scoreBatchFull(inputs, batchRef) {
  const scored = [...inputs].map((inp) => scorePathFull(inp, batchRef));
  const kept = scored.filter((s) => !s.discarded);
  const dropped = scored.filter((s) => s.discarded);
  kept.sort((a, b) => Number(b.confidence) - Number(a.confidence));
  return makeRankedOutput({ ranked: kept, discarded: dropped });
}
