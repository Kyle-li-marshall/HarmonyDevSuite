import fs from "node:fs";
import path from "node:path";

import { batchReferenceFromDict, modelPathFromDict } from "./parse.js";
import { scoreBatchFull } from "./pipeline.js";
import { rankedOutputToDict } from "./score.js";

/**
 * @param {string} filePath
 */
export function loadBatch(filePath) {
  const raw = fs.readFileSync(filePath, { encoding: "utf8" });
  return JSON.parse(raw);
}

/**
 * @param {unknown} raw
 * @param {string} base
 */
export function runJson(raw, base) {
  if (!raw || typeof raw !== "object") {
    throw new Error(
      "输入须为 JSON 对象，且包含 processedChains、stack_key、leak_object_id 与 paths",
    );
  }
  const o = /** @type {Record<string, unknown>} */ (raw);
  const pathsRaw = o.paths;
  if (pathsRaw == null) {
    throw new Error("缺少 paths");
  }
  if (o.processedChains == null) {
    throw new Error("缺少 processedChains");
  }
  if (o.leak_object_id == null) {
    throw new Error("缺少 leak_object_id");
  }
  if (o.stack_key === undefined) {
    throw new Error("缺少 stack_key");
  }
  if (!Array.isArray(pathsRaw)) {
    throw new Error("paths 须为数组");
  }
  const batchRef = batchReferenceFromDict(o, base);
  const inputs = pathsRaw.map((x) => modelPathFromDict(x));
  const out = scoreBatchFull(inputs, batchRef);
  return rankedOutputToDict(out);
}

/**
 * @param {string} inputPath
 */
export function runFile(inputPath) {
  const raw = loadBatch(inputPath);
  const base = path.dirname(path.resolve(inputPath));
  return runJson(raw, base);
}

/**
 * @param {Record<string, unknown>} data
 * @param {string} outputPath
 */
export function dumpJson(data, outputPath) {
  fs.writeFileSync(
    outputPath,
    `${JSON.stringify(data, null, 2)}\n`,
    { encoding: "utf8" },
  );
}
