/** 阶段3：logprob 钳制到 [0,1] */

/** @param {number} raw */
export function clampLogprobStability(raw) {
  return Math.max(0, Math.min(1, Number(raw)));
}
