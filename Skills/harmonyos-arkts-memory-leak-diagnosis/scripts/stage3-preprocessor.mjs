#!/usr/bin/env node
/**
 * stage3-preprocessor.mjs — deterministic Stage 3 (3.0–3.4) without LLM.
 *
 * Usage:
 *   node stage3-preprocessor.mjs \
 *     --stage2=/path/stage3_input.json \
 *     --projectRoot=/path/to/repo \
 *     --runDir=/path/runs/YYYY-MM-DD-HHmmss \
 *     --skillDir=/path/to/skill \
 *     --stackKey="..." \
 *     --output=/path/stage3_output.json
 */

import { readFileSync, writeFileSync, existsSync, accessSync, readdirSync, constants as fsConstants } from 'node:fs';
import { resolve, join, relative } from 'node:path';
import { spawnSync } from 'node:child_process';
import process from 'node:process';

// ---------------------------------------------------------------------------
// Constants (aligned with prompts/stage3_preprocess_agent.md)
// ---------------------------------------------------------------------------

const GHOST_PREFIXES = ['@ohos/', 'system/', 'native_', 'tagged_'];
const GHOST_TYPES = new Set(['FixedArray', 'WeakArrayList', 'Map', 'Transition', 'HiddenClass']);
const GHOST_NAMES = new Set(['anonymous', 'context']);

const VM_BLACKLIST = new Set(
  [
    'js_shared_object',
    'jssharedobject',
    'jsobject',
    'jsarray',
    'lexicalenv',
    'hiddenclass',
    'fixedarray',
    'weakarraylist',
    'transition',
    'taggedvalue',
    'jsfunction',
    'jspromise',
    'jsproxy',
  ].map((s) => s.toLowerCase()),
);

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

function parseArgs(argv) {
  const out = {};
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const eq = a.indexOf('=');
      if (eq === -1) throw new Error(`Missing value for ${a}`);
      const key = a.slice(2, eq);
      out[key] = a.slice(eq + 1);
    }
  }
  const required = ['stage2', 'projectRoot', 'runDir', 'skillDir', 'output'];
  for (const k of required) {
    if (!out[k]) throw new Error(`Missing required --${k}=`);
  }
  out.stackKey = out.stackKey ?? '';
  return out;
}

// ---------------------------------------------------------------------------
// Class name helpers
// ---------------------------------------------------------------------------

function extractSimpleClassName(raw) {
  if (raw == null || raw === '') return '';
  let s = String(raw);
  s = s.replace(/\(line:\d+\)$/i, '');
  if (s.includes('#')) {
    s = s.slice(s.lastIndexOf('#') + 1);
  }
  if (s.includes('::')) {
    s = s.slice(s.lastIndexOf('::') + 2);
  }
  if (s.includes('.')) {
    s = s.slice(s.lastIndexOf('.') + 1);
  }
  return s.trim();
}

function nodeStringStartsWithGhostPrefix(nodeStr) {
  const n = String(nodeStr ?? '');
  return GHOST_PREFIXES.some((p) => n.startsWith(p));
}

function isMeaninglessForAllocationSearch(searchClass) {
  const s = searchClass;
  if (!s || s.length < 4) return true;
  if (VM_BLACKLIST.has(s.toLowerCase())) return true;
  if (/^[a-z][a-z0-9_]*_[a-z0-9_]*$/.test(s)) return true;
  return false;
}

function isPascalCaseCandidate(s) {
  return /^[A-Z][A-Za-z0-9]*$/.test(s) && s.length >= 4 && !VM_BLACKLIST.has(s.toLowerCase()) && !isMeaninglessForAllocationSearch(s);
}

function addUnique(arr, item) {
  if (!arr.includes(item)) arr.push(item);
}

// ---------------------------------------------------------------------------
// Glob-like path search (suffix match under projectRoot)
// ---------------------------------------------------------------------------

const DIR_BLACKLIST = new Set([
  'node_modules',
  'oh_modules',
  '.git',
  'build',
  'dist',
  '.cxx',
  'libs',
  'har',
  'outputs',
  'intermediates',
  '.idea',
  '.vscode',
  '.temp',
  '.cache',
]);

function findBySuffix(root, pathSuffix, { maxDepth = 8, maxResults = 2 } = {}) {
  const want = pathSuffix.replace(/\\/g, '/');
  const results = [];

  function walk(dir, depth) {
    if (depth > maxDepth || results.length >= maxResults) return;

    let entries;
    try {
      entries = readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }

    for (const ent of entries) {
      if (results.length >= maxResults) return;

      const fullPath = join(dir, ent.name);
      if (ent.isDirectory()) {
        if (DIR_BLACKLIST.has(ent.name)) continue;
        walk(fullPath, depth + 1);
      } else if (ent.isFile()) {
        const rel = relative(root, fullPath).replace(/\\/g, '/');
        if (rel.endsWith(want)) results.push(rel);
      }
    }
  }

  walk(root, 0);
  return results;
}

function findBySuffixInDir(baseDir, pathSuffix, options = {}) {
  if (!existsSync(baseDir)) return [];
  // Reuse the existing capped search but scoped to baseDir
  return findBySuffix(baseDir, pathSuffix, options);
}

function globSuffixPatterns(filePath) {
  const norm = filePath.replace(/\\/g, '/');
  const parts = norm.split('/').filter(Boolean);
  const out = [];
  if (parts.length >= 3) out.push(parts.slice(-3).join('/'));
  if (parts.length >= 2) out.push(parts.slice(-2).join('/'));
  if (parts.length >= 1) out.push(parts[parts.length - 1]);
  return [...new Set(out)];
}

// ---------------------------------------------------------------------------
// 3.1 Filter
// ---------------------------------------------------------------------------

function fileExistsUnderRoot(projectRoot, rel) {
  if (!rel) return false;
  try {
    return existsSync(resolve(projectRoot, rel));
  } catch {
    return false;
  }
}

function shouldRemoveGhostNode(n, projectRoot) {
  const nodeStr = n.node ?? '';
  const type = n.type ?? '';
  const simple = extractSimpleClassName(nodeStr);

  if (GHOST_TYPES.has(type)) return { remove: true, reason: `ghost_type:${type}` };

  if (nodeStringStartsWithGhostPrefix(nodeStr)) return { remove: true, reason: 'ghost_prefix' };
  if (GHOST_PREFIXES.some((p) => simple.startsWith(p))) return { remove: true, reason: 'ghost_simple_prefix' };

  const sn = simple.toLowerCase();
  if (GHOST_NAMES.has(sn)) {
    const fp = n.filePath;
    if (!fp || !fileExistsUnderRoot(projectRoot, fp)) {
      return { remove: true, reason: `ghost_name:${simple}` };
    }
  }

  return { remove: false };
}

function annotateWeakAndNapi(n) {
  const nodeStr = String(n.node ?? '');
  const typeStr = String(n.type ?? '');
  const hay = `${nodeStr} ${typeStr}`;
  if (hay.includes('WeakRef') || hay.includes('FinalizationRegistry')) {
    n.weakRef = true;
  }
  if (hay.toLowerCase().includes('napi_ref')) {
    n.napiRef = true;
  }
}

function filterChain(chain, projectRoot) {
  const removedNodes = [];
  const kept = [];
  for (const n of chain) {
    const copy = { ...n };
    annotateWeakAndNapi(copy);
    const { remove, reason } = shouldRemoveGhostNode(copy, projectRoot);
    if (remove) {
      removedNodes.push({ node: copy.node, distance: copy.distance, reason });
      continue;
    }
    kept.push(copy);
  }
  const filteredPath = kept.map((x) => x.node).join(' → ');
  return { filteredChain: kept, removedNodes, filteredPath };
}

// ---------------------------------------------------------------------------
// 3.2 Allocation sites
// ---------------------------------------------------------------------------

function findAllocationSites(projectRoot, searchFile, searchClass, degradation) {
  if (!searchFile || !fileExistsUnderRoot(projectRoot, searchFile)) {
    degradation.no_allocation_sites = true;
    return [];
  }
  const fullPath = resolve(projectRoot, searchFile);
  let text;
  try {
    text = readFileSync(fullPath, 'utf8');
  } catch {
    degradation.no_allocation_sites = true;
    return [];
  }
  const lines = text.split(/\r?\n/);
  const pattern = `new ${searchClass}(`;
  const hits = [];
  for (let i = 0; i < lines.length; i++) {
    if (lines[i].includes(pattern)) hits.push({ file: searchFile, line: i + 1 });
  }
  hits.sort((a, b) => a.line - b.line);
  const top = hits.slice(0, 3);
  if (top.length === 0) degradation.no_allocation_sites = true;
  return top;
}

function runAllocationInference(originalChain, filteredChain, projectRoot, degradation) {
  if (!originalChain.length) {
    degradation.no_allocation_sites = true;
    return { allocationSites: [], searchClass: '' };
  }
  const leakNode = originalChain[originalChain.length - 1];
  let searchClass = extractSimpleClassName(leakNode.node);
  let searchFile = leakNode.filePath ?? '';

  if (isMeaninglessForAllocationSearch(searchClass)) {
    const sorted = [...filteredChain].sort((a, b) => (b.distance ?? 0) - (a.distance ?? 0));
    let found = false;
    for (const n of sorted) {
      const candidate = extractSimpleClassName(n.node);
      const fp = n.filePath;
      if (!fp) continue;
      if (!isPascalCaseCandidate(candidate)) continue;
      searchClass = candidate;
      searchFile = fp;
      found = true;
      break;
    }
    if (!found) {
      degradation.no_allocation_sites = true;
      return { allocationSites: [], searchClass: '' };
    }
  }

  const allocationSites = findAllocationSites(projectRoot, searchFile, searchClass, degradation);
  return { allocationSites, searchClass };
}

// ---------------------------------------------------------------------------
// 3.3 Parser + source files
// ---------------------------------------------------------------------------

function runArktsParser(projectRoot, skillDir, runDir, existingFiles, degradation) {
  const parsedOutputPath = resolve(join(runDir, 'parsed.json'));
  const parserPath = resolve(skillDir, 'scripts', 'arkts-parser.mjs');
  if (!existsSync(parserPath)) {
    degradation.no_parser = true;
    degradation.parser_error = `arkts-parser.mjs not found: ${parserPath}`;
    return { callGraph: [], parsedJsonPath: '' };
  }
  if (existingFiles.length === 0) {
    degradation.no_parser = true;
    degradation.parser_error = 'no existing chain files to parse';
    return { callGraph: [], parsedJsonPath: '' };
  }
  const args = [parserPath, ...existingFiles, `--output=${parsedOutputPath}`];
  const r = spawnSync(process.execPath, args, {
    cwd: projectRoot,
    encoding: 'utf8',
    maxBuffer: 64 * 1024 * 1024,
  });
  if (r.status !== 0) {
    degradation.no_parser = true;
    degradation.parser_error = (r.stderr || r.stdout || `exit ${r.status}`).slice(0, 2000);
    return { callGraph: [], parsedJsonPath: '' };
  }
  let parsed;
  try {
    parsed = JSON.parse(readFileSync(parsedOutputPath, 'utf8'));
  } catch (e) {
    degradation.no_parser = true;
    degradation.parser_error = `Failed to read parsed.json: ${e.message}`;
    return { callGraph: [], parsedJsonPath: '' };
  }
  const callGraph = parsed?.crossFile?.callGraph ?? [];
  return { callGraph, parsedJsonPath: parsedOutputPath };
}

/** 仅保留与 chain 源文件相关的边，并设上限，减轻阶段四 SubAgent 输入体积 */
function filterAndCapCallGraph(rawCallGraph, existingFiles, degradation) {
  const list = Array.isArray(rawCallGraph) ? rawCallGraph : [];
  if (list.length === 0) {
    return [];
  }
  const chainFileSet = new Set(existingFiles);
  const filtered = list.filter(
    (e) => chainFileSet.has(e?.from?.file) || chainFileSet.has(e?.to?.file),
  );
  const CALL_GRAPH_CAP = 50;
  if (filtered.length > CALL_GRAPH_CAP) {
    degradation.callGraph_truncated = true;
    degradation.callGraph_truncated_from = filtered.length;
  }
  return filtered.slice(0, CALL_GRAPH_CAP);
}

function correctSourceFiles(sourceFiles, projectRoot, degradation) {
  const out = [...sourceFiles];
  for (let i = 0; i < out.length; i++) {
    const fp = out[i];
    if (!fp) continue;
    if (fileExistsUnderRoot(projectRoot, fp)) continue;

    const norm = fp.replace(/\\/g, '/');
    const parts = norm.split('/').filter(Boolean);
    let resolved = null;
    let ambiguousLog = '';

    // -----------------------------------------------------------------------
    // Tier 1: Scoped (module-local) search using fp's path prefixes
    // -----------------------------------------------------------------------
    // Strategy: for fp = "a/b/c/d/e.ets"
    //   depth=1 -> search under projectRoot/a for "b/c/d/e.ets"
    //   depth=2 -> search under projectRoot/a/b for "c/d/e.ets"
    // We skip suffixes without at least one '/' (pure filenames are too
    // vague for scoped search and are left for Tier 2).
    // We iterate from depth=1 upward (wider scope first) because the first
    // directory level often corresponds to the module/feature boundary.
    for (let depth = 1; depth < parts.length && !resolved; depth++) {
      const suffix = parts.slice(depth).join('/');
      if (!suffix.includes('/')) continue;

      const searchRoot = resolve(projectRoot, ...parts.slice(0, depth));
      const hits = findBySuffixInDir(searchRoot, suffix, {
        maxDepth: 8,
        maxResults: 2,
      });

      if (hits.length === 1) {
        // Reconstruct path relative to projectRoot
        const prefix = parts.slice(0, depth).join('/');
        resolved = `${prefix}/${hits[0]}`;
        break;
      }

      if (hits.length > 1) {
        ambiguousLog = `${fp}: local_ambiguous(${parts
          .slice(0, depth)
          .join('/')}): 命中 ${hits.length} 条`;
        // DO NOT break here. Continue to next depth or Tier 2.
      }
    }

    // -----------------------------------------------------------------------
    // Tier 2: Full-repository fallback (original behavior, but capped)
    // -----------------------------------------------------------------------
    if (!resolved) {
      const patterns = globSuffixPatterns(fp);
      for (const suf of patterns) {
        const hits = findBySuffix(projectRoot, suf, {
          maxDepth: 8,
          maxResults: 2,
        });
        if (hits.length === 1) {
          resolved = hits[0];
          break;
        }
        if (hits.length > 1) {
          ambiguousLog = `${fp}: glob_ambiguous: 命中 ${hits.length} 条`;
          break;
        }
      }
    }

    if (resolved) {
      out[i] = resolved;
    } else {
      if (ambiguousLog) {
        addUnique(degradation.missing_source_files, ambiguousLog);
      } else if (!degradation.missing_source_files.some((m) => m.startsWith(`${fp}:`))) {
        addUnique(degradation.missing_source_files, fp);
      }
    }
  }
  return out;
}

function buildLeakObjectFocus(leakClassName, chain, projectRoot, degradation) {
  const simple = extractSimpleClassName(leakClassName);
  const target = chain.find((n) => n.node && String(n.node).includes(simple));
  let filePath = target?.filePath ?? null;
  let line = target?.line ?? 0;
  if (!filePath) {
    const hits = findBySuffix(projectRoot, `${simple}.ets`, { maxDepth: 8, maxResults: 2 });
    if (hits.length === 1) {
      filePath = hits[0];
      line = 0;
    } else if (hits.length > 1) {
      addUnique(
        degradation.missing_source_files,
        `leakObjectFocus(${simple}.ets): glob_ambiguous: 命中 ${hits.length} 条`,
      );
    }
  }
  return { className: leakClassName, filePath, line };
}

function buildKeyNodeFocus(selectedResult, chain) {
  const keyNode = selectedResult?.matchDetails?.evidence?.keyNode ?? '';
  const evidenceDist = selectedResult?.matchDetails?.evidence?.distance ?? 0;
  const keyNodeInChain = chain.find((n) => n.node && String(n.node).includes(keyNode));

  let focusFilePath = null;
  let focusLine = 0;

  if (keyNodeInChain?.filePath) {
    focusFilePath = keyNodeInChain.filePath;
    focusLine = keyNodeInChain.line ?? 0;
  } else if (keyNodeInChain) {
    const adjacentNode = chain.find(
      (n) => n.distance === (keyNodeInChain.distance ?? 0) + 1 && n.filePath,
    );
    focusFilePath = adjacentNode?.filePath ?? null;
    focusLine = adjacentNode?.line ?? 0;
  }

  return {
    node: keyNode,
    distance: evidenceDist,
    filePath: focusFilePath,
    line: focusLine,
  };
}

function buildSourceFileReachable(sourceFiles, projectRoot, degradation) {
  const sourceFileReachable = {};
  for (const f of sourceFiles) {
    const p = resolve(projectRoot, f);
    try {
      accessSync(p, fsConstants.R_OK);
      sourceFileReachable[f] = true;
    } catch {
      sourceFileReachable[f] = false;
      addUnique(degradation.unreachable_files, f);
      addUnique(degradation.missing_source_files, f);
    }
  }
  return sourceFileReachable;
}

// ---------------------------------------------------------------------------
// Module-context expansion: when leak object lives in a business module,
// proactively include Router / Service / Manager files from the same module
// so that Stage-4 SubAgents can analyse routing-level lifecycle bypass.
// ---------------------------------------------------------------------------

const MODULE_BOUNDARY_MARKERS = ['business_modules', 'features', 'modules', 'src'];
const EXPANSION_NAME_PATTERNS = ['Router', 'Service', 'Manager','Controller','Enter','Launch'];
const EXPANSION_SUFFIX_PATTERNS = ['Router.ets', 'Service.ets', 'Manager.ets','Controller.ets'];
const EXPANSION_MAX_FILES_PER_PATTERN = 3;
const EXPANSION_MAX_TOTAL = 8;

function detectModuleRoot(filePath) {
  if (!filePath) return '';
  const norm = filePath.replace(/\\/g, '/');
  const parts = norm.split('/').filter(Boolean);
  for (let i = 0; i < parts.length; i++) {
    if (MODULE_BOUNDARY_MARKERS.includes(parts[i]) && i + 1 < parts.length) {
      return parts.slice(0, i + 2).join('/');
    }
  }
  return '';
}

function findExpansionCandidates(moduleRoot,  projectRoot) {
  const candidates = [];
  if (!moduleRoot) return candidates;
  const fullModulePath = resolve(projectRoot, moduleRoot);
  if (!existsSync(fullModulePath)) return candidates;

  // 1. suffix patterns
  for (const suffix of EXPANSION_SUFFIX_PATTERNS) {
    if (candidates.length >= EXPANSION_MAX_TOTAL) break;
    const hits = findBySuffix(fullModulePath, suffix, { maxDepth: 8, maxResults: EXPANSION_MAX_FILES_PER_PATTERN });
    for (const h of hits) {
      const rel = relative(projectRoot, resolve(fullModulePath, h)).replace(/\\/g, '/');
      if (!candidates.includes(rel)) candidates.push(rel);
      if (candidates.length >= EXPANSION_MAX_TOTAL) break;
    }
  }
  // 2. name patterns
  if (candidates.length < EXPANSION_MAX_TOTAL) {
    const remaining = EXPANSION_MAX_TOTAL - candidates.length;
    const keywordHits = findFilesByNameKeywords(fullModulePath, EXPANSION_NAME_PATTERNS, {
      maxDepth: 8,
      maxResults: remaining,
    });
    for (const h of keywordHits) {
      const rel = relative(projectRoot, resolve(fullModulePath, h)).replace(/\\/g, '/');
      if (!candidates.includes(rel)) candidates.push(rel);
      if (candidates.length >= EXPANSION_MAX_TOTAL) break;
    }
  }
  return candidates;
}

/**Walk a directory and collect files whose basename contains any of the keywords */
function findFilesByNameKeywords(rootDir, keywords, { maxDepth = 8, maxResults = 5 } = {}) {
  const results = [];
  function walk(dir, depth) {
    if (depth > maxDepth || results.length >= maxResults) return;
    let entries;
    try {
      entries = readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const ent of entries) {
      if (results.length >= maxResults) return;
      const fullPath = join(dir, ent.name);
      if (ent.isDirectory()) {
        if (DIR_BLACKLIST.has(ent.name)) continue;
        walk(fullPath, depth + 1);
      } else if (ent.isFile()) {
        const base = ent.name;
        if (keywords.some((kw) => base.includes(kw)) && base.endsWith('.ets')) {
          results.push(relative(rootDir, fullPath).replace(/\\/g, '/'));
        } 
      }
    }
  }
  walk(rootDir, 0);
  return results;
}

function expandSourceFilesByModuleContext(sourceFiles, chain, leakObjectFocus, projectRoot, degradation) {
  const expanded = [...sourceFiles];

  //Determine moudule root from leakObjectFocus first, then fall back to chain files
  let moduleRoot = detectModuleRoot(leakObjectFocus?.filePath);
  if (!moduleRoot){
    for (const n of chain) {
      moduleRoot = detectModuleRoot(n.filePath);
      if (moduleRoot) break;
    }
  }
  if (!moduleRoot)return expanded;
  const candidates = findExpansionCandidates(moduleRoot, projectRoot);
  for (const c of candidates) {
    if (!expanded.includes(c)) expanded.push(c);
  }
  if (candidates.length > 0) {
    addUnique(degradation.missing_source_files, `module_expansion(${moduleRoot}): added ${candidates.length} files`);
  }
  return expanded;
}

// ---------------------------------------------------------------------------
// 3.4 Quality check
// ---------------------------------------------------------------------------

function isProbablySystemKeyNode(node) {
  const s = String(node ?? '');
  return /LexicalEnv|JSObject|JSArray|SyntheticRoot|WeakRef|HiddenClass|FixedArray/i.test(s);
}

function runQualityCheck(analysisItem, filteredChainForGhostCheck, searchClass, chain, projectRoot) {
  const warnings = [];
  const missingInfo = [];
  const deg = analysisItem.degradation;
  const reach = analysisItem.sourceFileReachable ?? {};
  const lofp = analysisItem.leakObjectFocus?.filePath;

  if (lofp && reach[lofp] !== true) {
    if (!deg.unreachable_files?.includes(lofp)) {
      warnings.push('WARNING: leakObjectFocus file not reachable');
    }
  }

  const kn = analysisItem.keyNodeFocus;
  if (kn?.filePath == null && kn?.node && !isProbablySystemKeyNode(kn.node)) {
    warnings.push('WARNING: keyNodeFocus filePath unresolved');
  }

  for (const site of analysisItem.allocationSites ?? []) {
    const file = site.file;
    const line = site.line;
    if (!file || !line) {
      warnings.push('WARNING: allocation site not verified');
      continue;
    }
    const full = resolve(projectRoot, file);
    let chunk = '';
    try {
      const lines = readFileSync(full, 'utf8').split(/\r?\n/);
      const start = Math.max(0, line - 3);
      chunk = lines.slice(start, start + 5).join('\n');
    } catch {
      warnings.push('WARNING: allocation site not verified');
      continue;
    }
    if (!searchClass || !chunk.includes(`new ${searchClass}(`)) {
      warnings.push('WARNING: allocation site not verified');
    }
  }

  for (const n of filteredChainForGhostCheck) {
    const nodeStr = n.node ?? '';
    const simple = extractSimpleClassName(nodeStr);
    if (nodeStringStartsWithGhostPrefix(nodeStr) || GHOST_TYPES.has(n.type)) {
      warnings.push('WARNING: ghost nodes still present');
      break;
    }
    if (GHOST_PREFIXES.some((p) => simple.startsWith(p))) {
      warnings.push('WARNING: ghost nodes still present');
      break;
    }
  }

  const falseKeys = Object.keys(reach).filter((k) => reach[k] === false);
  for (const k of falseKeys) {
    if (!deg.unreachable_files?.includes(k)) {
      warnings.push('WARNING: degradation info inconsistent');
      break;
    }
  }

  if (deg.no_allocation_sites && (analysisItem.allocationSites?.length ?? 0) === 0) {
    missingInfo.push('no allocation sites');
  }

  const degraded =
    !!deg.no_stack_key ||
    !!deg.no_allocation_sites ||
    !!deg.no_parser ||
    !!(deg.parser_error && String(deg.parser_error).length > 0) ||
    (deg.missing_source_files?.length ?? 0) > 0 ||
    (deg.unreachable_files?.length ?? 0) > 0;

  return {
    allPassed: warnings.length === 0,
    degraded,
    missingInfo,
    warnings,
    action: degraded ? 'proceed_with_degradation' : 'proceed',
  };
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------

function main() {
  let args;
  try {
    args = parseArgs(process.argv);
  } catch (e) {
    console.error(e.message);
    process.exit(1);
  }

  const projectRoot = resolve(args.projectRoot);
  const runDir = resolve(args.runDir);
  const skillDir = resolve(args.skillDir);
  const stackKey = args.stackKey ?? '';

  let stage2;
  try {
    stage2 = JSON.parse(readFileSync(resolve(args.stage2), 'utf8'));
  } catch (e) {
    console.error(`Failed to read stage2 JSON: ${e.message}`);
    process.exit(1);
  }

  const pc0 = stage2?.stage1Output?.processedChains?.[0];
  if (!pc0) {
    console.error('stage2.stage1Output.processedChains[0] missing');
    process.exit(1);
  }

  const chain = Array.isArray(pc0.chain) ? pc0.chain : [];
  const leakObject = pc0.leakObject ?? {};
  const leakClassName = leakObject.className ?? '';

  const discardedList = stage2.discardedResults ?? [];
  const degradation = {
    missing_source_files: [],
    unreachable_files: [],
    no_allocation_sites: false,
    no_parser: false,
    parser_error: '',
    no_stack_key: false,
    callGraph_truncated: false,
    callGraph_truncated_from: 0,
    discarded_truncated: discardedList.length > 3,
  };

  if (!stackKey) degradation.no_stack_key = true;



  // Step 3.1: Ghost path filtering
  const { filteredChain, removedNodes, filteredPath } = filterChain(chain, projectRoot);

  // Step 3.2: Allocation site inference
  const { allocationSites, searchClass } = runAllocationInference(chain, filteredChain, projectRoot, degradation);

  // Extract source file paths from chain nodes
  const sourceFilesRaw = [...new Set(
    filteredChain
      .map((n) => n.filePath)
      .filter((fp) => fp && !fp.startsWith('_GLOBAL'))
  )];

  // Step 3.3: AST parser
  const existingFiles = sourceFilesRaw.filter((fp) => fileExistsUnderRoot(projectRoot, fp));
  const { callGraph: rawCallGraph, parsedJsonPath } = runArktsParser(projectRoot, skillDir, runDir, existingFiles, degradation);

  const analysisItem = {
    step2SelectedResult: stage2.selectedResult,
    step2DiscardedResults: discardedList.slice(0, 3),
    className: leakClassName,
    retainedSize: `${leakObject.retainedSize ?? 0} bytes`,
    retainedSizePercent: `${leakObject.retainedSizePercent ?? 0}%`,
    filteredPath,
    removedNodes,
    allocationSites,
    chain: [...chain],
    leakObjectFocus: { className: leakClassName, filePath: null, line: 0 },
    stack_key: stackKey,
    keyNodeFocus: { node: '', distance: 0, filePath: null, line: 0 },
    sourceFiles: [],
    sourceFileReachable: {},
    callGraph: [],
    parsedJsonPath: '',
    degradation,
  };
  analysisItem.callGraph = filterAndCapCallGraph(rawCallGraph, existingFiles, degradation);
  analysisItem.parsedJsonPath = parsedJsonPath;

  let sourceFiles = correctSourceFiles(sourceFilesRaw, projectRoot, degradation);
  
  // Build leakObjectFocus early so module expansion can use it
  const leakObjectFocusEarly = buildLeakObjectFocus(leakClassName, chain, projectRoot, degradation);
  analysisItem.leakObjectFocus = leakObjectFocusEarly;

  // Expand source files by module context
  sourceFiles = expandSourceFilesByModuleContext(sourceFiles, chain, leakObjectFocusEarly, projectRoot, degradation);

  analysisItem.sourceFiles = sourceFiles;

  analysisItem.keyNodeFocus = buildKeyNodeFocus(stage2.selectedResult, chain);

  analysisItem.sourceFileReachable = buildSourceFileReachable(sourceFiles, projectRoot, degradation);

  const qualityCheck = runQualityCheck(analysisItem, filteredChain, searchClass, chain, projectRoot);

  const out = {
    analysisItem,
    qualityCheck,
  };

  try {
    writeFileSync(resolve(args.output), JSON.stringify(out, null, 2), 'utf8');
  } catch (e) {
    console.error(`Failed to write output: ${e.message}`);
    process.exit(1);
  }
}

main();
