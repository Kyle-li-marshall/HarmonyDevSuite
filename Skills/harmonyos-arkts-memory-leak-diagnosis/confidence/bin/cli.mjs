#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";

import { dumpJson, runFile, runJson } from "../lib/io.js";

function printHelp() {
  console.error(
    `Usage:
  leak-confidence score -i <input.json> -o <output.json>
  leak-confidence score --stdin --stdout [--base <dir>]

  --stdin    Read batch JSON from stdin (no -i -o; no file I/O for batch/ranked)
  --stdout   Write ranked output JSON to stdout
  --base     Base directory for relative paths in batch (e.g. projectPath). Default: cwd. Used with --stdin --stdout.
`,
  );
}

/**
 * @param {string[]} argv
 */
export function main(argv) {
  const args = argv.slice(2);
  if (args.length === 0 || args[0] === "-h" || args[0] === "--help") {
    printHelp();
    return args.length === 0 ? 1 : 0;
  }
  if (args[0] !== "score") {
    printHelp();
    return 1;
  }
  let inputPath = null;
  let outputPath = null;
  let useStdin = false;
  let useStdout = false;
  let base = null;
  for (let i = 1; i < args.length; i += 1) {
    const a = args[i];
    if (a === "-i" || a === "--input") {
      inputPath = args[++i];
    } else if (a === "-o" || a === "--output") {
      outputPath = args[++i];
    } else if (a === "--stdin") {
      useStdin = true;
    } else if (a === "--stdout") {
      useStdout = true;
    } else if (a === "--base") {
      base = args[++i];
    }
  }

  if (useStdin && useStdout) {
    if (inputPath || outputPath) {
      console.error("error: -i / -o cannot be used with --stdin --stdout");
      printHelp();
      return 1;
    }
    const stdin = fs.readFileSync(0, { encoding: "utf8" });
    const baseAbs = path.resolve(base ?? process.cwd());
    const raw = /** @type {unknown} */ (JSON.parse(stdin));
    const result = runJson(raw, baseAbs);
    process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
    return 0;
  }

  if (useStdin || useStdout) {
    console.error("error: --stdin and --stdout must be used together");
    printHelp();
    return 1;
  }

  if (!inputPath || !outputPath) {
    printHelp();
    return 1;
  }
  const inAbs = path.resolve(inputPath);
  const outAbs = path.resolve(outputPath);
  const result = runFile(inAbs);
  dumpJson(result, outAbs);
  return 0;
}

process.exit(main(process.argv));
