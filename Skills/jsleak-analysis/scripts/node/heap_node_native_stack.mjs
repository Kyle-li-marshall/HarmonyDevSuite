#!/usr/bin/env node

import fs from 'node:fs/promises';
import path from 'node:path';

const defaultNodeId = '66977';
const objectIdMapMarker = Buffer.from('"objectIdMap"');
const nodesMarker = Buffer.from('"nodes":[');
const edgesMarker = Buffer.from('"edges":[');
const stringsMarker = Buffer.from('"strings":[');
const searchChunkSize = 16 * 1024 * 1024;

const originalEmitWarning = process.emitWarning.bind(process);
process.emitWarning = (warning, ...args) => {
  const message = typeof warning === 'string' ? warning : String(warning?.message || warning);
  const type = typeof args[0] === 'string' ? args[0] : warning?.name;
  if (type === 'ExperimentalWarning' && message.includes('SQLite')) {
    return;
  }
  originalEmitWarning(warning, ...args);
};

process.on('warning', warning => {
  if (
    warning.name === 'ExperimentalWarning' &&
    String(warning.message || '').includes('SQLite')
  ) {
    return;
  }
  console.warn(warning.stack || warning.message || String(warning));
});

function usage() {
  return [
    'Usage:',
    '  node heap_node_native_stack.mjs --case-dir <dir> [--node-id <id>]',
    '',
    'Options:',
    '  --case-dir <dir>           Directory containing .heapsnapshot and *_native_hook.db',
    '  --snapshot <file>          Explicit heapsnapshot path',
    '  --native-hook-db <file>    Explicit native hook db path',
    '  --node-id <id>             One node id; may be repeated',
    '  --node-ids <ids>           Comma/space separated node ids',
    '  --node-ids-file <file>     JSON or text file containing node ids',
    '  --cluster-json <file>      heap_cluster.js sidecar JSON; uses distance=0 node ids',
    '  --group-by-name            Use each input node id as a seed name, aggregate same-name stacks, output Top1',
    '  --out-dir <dir>            Output directory; defaults to case dir/snapshot dir',
    '  --help                     Show this help',
    '',
    `Default node id when none is provided: ${defaultNodeId}`,
  ].join('\n');
}

const nativeStackValueOptions = new Set([
  '--case-dir', '--snapshot', '--native-hook-db', '--node-id', '--node-ids',
  '--node-ids-file', '--cluster-json', '--out-dir',
]);

function splitNativeStackOption(rawArg) {
  const equalsIndex = rawArg.indexOf('=');
  return equalsIndex >= 0
    ? { option: rawArg.slice(0, equalsIndex), inlineValue: rawArg.slice(equalsIndex + 1) }
    : { option: rawArg, inlineValue: null };
}

function readNativeStackOptionValue(argv, index, option, inlineValue) {
  if (inlineValue !== null) {
    return { value: inlineValue, nextIndex: index };
  }
  const nextIndex = index + 1;
  if (nextIndex >= argv.length) {
    throw new Error(`Missing value for ${option}`);
  }
  return { value: argv[nextIndex], nextIndex };
}

function applyNativeStackOption(options, option, value) {
  const propertyByOption = {
    '--case-dir': 'caseDir',
    '--snapshot': 'snapshot',
    '--native-hook-db': 'nativeHookDb',
    '--cluster-json': 'clusterJson',
    '--out-dir': 'outDir',
  };
  if (propertyByOption[option]) {
    options[propertyByOption[option]] = value;
    return;
  }
  if (option === '--node-id' || option === '--node-ids') {
    options.nodeIds.push(...(option === '--node-id' ? [value] : splitNodeIds(value)));
    options.explicitNodeInput = true;
    return;
  }
  if (option === '--node-ids-file') {
    options.nodeIdsFiles.push(value);
    options.explicitNodeInput = true;
    return;
  }
  throw new Error(`Unknown option: ${option}`);
}

function parseArgs(argv) {
  const options = { nodeIds: [], nodeIdsFiles: [], explicitNodeInput: false };
  for (let index = 0; index < argv.length; index += 1) {
    const rawArg = argv[index];
    if (rawArg === '--help' || rawArg === '-h') {
      options.help = true;
      continue;
    }
    if (!rawArg.startsWith('--')) {
      throw new Error(`Unexpected positional argument: ${rawArg}`);
    }
    const { option, inlineValue } = splitNativeStackOption(rawArg);
    if (option === '--group-by-name') {
      options.groupByName = true;
      continue;
    }
    if (!nativeStackValueOptions.has(option)) {
      throw new Error(`Unknown option: ${option}`);
    }
    const optionValue = readNativeStackOptionValue(argv, index, option, inlineValue);
    index = optionValue.nextIndex;
    applyNativeStackOption(options, option, optionValue.value);
  }
  return options;
}

function splitNodeIds(input) {
  return String(input)
    .split(/[\s,;]+/u)
    .map(s => s.trim())
    .filter(Boolean);
}

function normalizeNodeId(value) {
  const s = String(value).trim();
  if (!s) {
    throw new Error('Empty node id');
  }
  if (/^0x[0-9a-f]+$/iu.test(s)) {
    return BigInt(s).toString(10);
  }
  if (/^[0-9]+$/u.test(s)) {
    return BigInt(s).toString(10);
  }
  throw new Error(`Invalid node id: ${value}`);
}

async function readNodeIdsFile(filePath) {
  const text = await fs.readFile(filePath, 'utf8');
  const trimmed = text.trim();
  if (!trimmed) {
    return [];
  }

  const ext = path.extname(filePath).toLowerCase();
  if (ext === '.json' || trimmed.startsWith('[') || trimmed.startsWith('{')) {
    return collectNodeIdsFromJson(JSON.parse(trimmed));
  }

  return splitNodeIds(trimmed);
}

function collectNodeIdJsonValue(item, nodeIds) {
  if (item == null) {
    return;
  }
  if (typeof item === 'string' || typeof item === 'number' || typeof item === 'bigint') {
    nodeIds.push(String(item));
    return;
  }
  if (Array.isArray(item)) {
    item.forEach(value => collectNodeIdJsonValue(value, nodeIds));
    return;
  }
  for (const key of ['node_id', 'nodeId', 'node_ids', 'nodeIds', 'id', 'ids']) {
    if (typeof item === 'object' && Object.prototype.hasOwnProperty.call(item, key)) {
      collectNodeIdJsonValue(item[key], nodeIds);
      return;
    }
  }
}

function collectNodeIdsFromJson(value) {
  const nodeIds = [];
  collectNodeIdJsonValue(value, nodeIds);
  return nodeIds;
}

function getDistanceZeroEntries(item) {
  if (Array.isArray(item.distance0_entries)) {
    return item.distance0_entries;
  }
  return Array.isArray(item.path_entries)
    ? item.path_entries.filter(entry => Number(entry.distance) === 0)
    : [];
}

function serializeClusterPathEntry(pathEntry) {
  return {
    name: pathEntry.name || '',
    'retained_size': pathEntry.retained_size ?? pathEntry.retainedSize ?? null,
    'retained_size_text': pathEntry.retained_size_text || '',
    distance: Number(pathEntry.distance ?? 0),
  };
}

function serializeClusterSeed(entry, item, fallbackCategory) {
  return {
    'node_id': normalizeNodeId(entry.node_id ?? entry.nodeId ?? entry.id),
    'object_name': entry.name || '',
    distance: Number(entry.distance ?? 0),
    'retained_size': entry.retained_size ?? entry.retainedSize ?? null,
    'retained_size_text': entry.retained_size_text || '',
    category: item.category || fallbackCategory,
    rank: item.rank ?? null,
    'cluster_key': item.key || '',
    'cluster_group_names': Array.isArray(item.group_names)
      ? item.group_names
      : (Array.isArray(item.groupNames) ? item.groupNames : []),
    'cluster_count': item.count ?? null,
    'cluster_retained_size': item.total_retained_size ?? item.totalRetainedSize ?? null,
    'cluster_retained_size_text': item.total_retained_size_text || '',
    'heap_percent': item.heap_percent ?? null,
    'root_type': item.root_type || item.rootType || '',
    'path_entries': Array.isArray(item.path_entries)
      ? item.path_entries.map(serializeClusterPathEntry)
      : [],
  };
}

function appendClusterSeeds(seeds, items, fallbackCategory) {
  if (!Array.isArray(items)) {
    return;
  }
  for (const item of items) {
    for (const entry of getDistanceZeroEntries(item)) {
      const nodeId = entry.node_id ?? entry.nodeId ?? entry.id;
      if (nodeId != null) {
        seeds.push(serializeClusterSeed(entry, item, fallbackCategory));
      }
    }
  }
}

async function readClusterDistance0Seeds(filePath) {
  const data = JSON.parse(await fs.readFile(filePath, 'utf8'));
  const seeds = [];
  appendClusterSeeds(seeds, data.business_top5, 'business');
  appendClusterSeeds(seeds, data.common_top5, 'common');
  if (seeds.length === 0) {
    throw new Error(`No distance=0 node ids found in cluster JSON: ${filePath}`);
  }

  return seeds;
}

function groupClusterSourcesByNodeId(seeds) {
  const result = new Map();
  for (const seed of seeds) {
    const sources = result.get(seed.node_id) || [];
    sources.push(seed);
    result.set(seed.node_id, sources);
  }
  return result;
}

async function resolveInputs(opts) {
  const caseDir = opts.caseDir ? path.resolve(opts.caseDir) : process.cwd();
  const snapshot = opts.snapshot
    ? path.resolve(opts.snapshot)
    : await findSingleFile(caseDir, file => file.toLowerCase().endsWith('.heapsnapshot'), 'heapsnapshot');
  const nativeHookDb = opts.nativeHookDb
    ? path.resolve(opts.nativeHookDb)
    : await findSingleFile(
      caseDir,
      file => file.toLowerCase().endsWith('.db') && file.toLowerCase().includes('native_hook'),
      'native hook db',
    );

  const outDir = path.resolve(
    opts.outDir ||
    opts.caseDir ||
    path.dirname(snapshot) ||
    process.cwd(),
  );

  const clusterJson = opts.clusterJson ? path.resolve(opts.clusterJson) : null;
  const clusterSeeds = clusterJson ? await readClusterDistance0Seeds(clusterJson) : [];
  const clusterSourcesByNodeId = groupClusterSourcesByNodeId(clusterSeeds);
  const nodeIdInputs = [...opts.nodeIds];
  if (clusterSeeds.length > 0) {
    nodeIdInputs.push(...clusterSeeds.map(seed => seed.node_id));
  }
  for (const file of opts.nodeIdsFiles) {
    nodeIdInputs.push(...await readNodeIdsFile(path.resolve(file)));
  }
  if (!opts.explicitNodeInput && !clusterJson && nodeIdInputs.length === 0) {
    nodeIdInputs.push(defaultNodeId);
  }
  if ((opts.explicitNodeInput || clusterJson) && nodeIdInputs.length === 0) {
    throw new Error('No node ids were provided by CLI or file');
  }

  const nodeIds = [...new Set(nodeIdInputs.map(normalizeNodeId))];

  return {
    caseDir,
    snapshot,
    nativeHookDb,
    outDir,
    nodeIds,
    groupByName: Boolean(opts.groupByName || clusterJson),
    clusterJson,
    clusterSeeds,
    clusterSourcesByNodeId,
  };
}

async function findSingleFile(dir, predicate, label) {
  const entries = await fs.readdir(dir, { withFileTypes: true });
  const matches = entries
    .filter(entry => entry.isFile() && predicate(entry.name))
    .map(entry => path.join(dir, entry.name))
    .sort((a, b) => a.localeCompare(b));

  if (matches.length === 0) {
    throw new Error(`Cannot find ${label} in ${dir}`);
  }
  if (matches.length > 1) {
    throw new Error(`Found multiple ${label} files in ${dir}; pass an explicit path`);
  }
  return matches[0];
}

async function findMarkerFromEnd(filePath, marker) {
  const handle = await fs.open(filePath, 'r');
  try {
    const stat = await handle.stat();
    let position = stat.size;
    let carry = Buffer.alloc(0);

    while (position > 0) {
      const readLength = Math.min(searchChunkSize, position);
      position -= readLength;

      const chunk = Buffer.allocUnsafe(readLength);
      await handle.read(chunk, 0, readLength, position);
      const combined = carry.length > 0 ? Buffer.concat([chunk, carry]) : chunk;
      const idx = combined.lastIndexOf(marker);
      if (idx >= 0) {
        return position + idx;
      }
      carry = chunk.subarray(0, Math.min(marker.length - 1, chunk.length));
    }
  } finally {
    await handle.close();
  }
  return -1;
}

async function findMarkerFromStart(filePath, marker, startOffset = 0) {
  const handle = await fs.open(filePath, 'r');
  try {
    const stat = await handle.stat();
    let position = startOffset;
    let carry = Buffer.alloc(0);

    while (position < stat.size) {
      const readLength = Math.min(searchChunkSize, stat.size - position);
      const chunk = Buffer.allocUnsafe(readLength);
      await handle.read(chunk, 0, readLength, position);
      const combined = carry.length > 0 ? Buffer.concat([carry, chunk]) : chunk;
      const idx = combined.indexOf(marker);
      if (idx >= 0) {
        return position - carry.length + idx;
      }
      carry = chunk.subarray(Math.max(0, chunk.length - marker.length + 1));
      position += readLength;
    }
  } finally {
    await handle.close();
  }
  return -1;
}

async function loadObjectIdMap(snapshotPath) {
  const markerOffset = await findMarkerFromEnd(snapshotPath, objectIdMapMarker);
  if (markerOffset < 0) {
    throw new Error(`objectIdMap not found in ${snapshotPath}`);
  }

  const handle = await fs.open(snapshotPath, 'r');
  try {
    const stat = await handle.stat();
    const readLength = stat.size - markerOffset;
    const buffer = Buffer.allocUnsafe(readLength);
    await handle.read(buffer, 0, readLength, markerOffset);
    const text = buffer.toString('utf8');
    const colon = text.indexOf(':');
    if (colon < 0) {
      throw new Error('Malformed objectIdMap property');
    }
    const objectStart = text.indexOf('{', colon + 1);
    if (objectStart < 0) {
      throw new Error('Malformed objectIdMap value');
    }
    const objectText = extractBalancedJsonObject(text, objectStart);
    return JSON.parse(objectText);
  } finally {
    await handle.close();
  }
}

function recordHeapNodeNameMetadata(node, state) {
  state.nameIndexCounts.set(
    node.nameIndex, (state.nameIndexCounts.get(node.nameIndex) || 0) + 1,
  );
  if (state.seedNodeIds.has(node.id)) {
    state.seedNameIndexes.set(node.id, node.nameIndex);
  }
  if (state.objectNodeIds.has(node.id)) {
    state.linkableNodeNameIndexes.set(node.id, node.nameIndex);
  }
}

function compareDecimalNodeIds(a, b) {
  return BigInt(a) < BigInt(b) ? -1 : (BigInt(a) > BigInt(b) ? 1 : 0);
}

function findSameNameNodeIds(linkableNodeNameIndexes, nameIndex) {
  const nodeIds = [];
  for (const [nodeId, linkableNameIndex] of linkableNodeNameIndexes) {
    if (linkableNameIndex === nameIndex) {
      nodeIds.push(nodeId);
    }
  }
  return nodeIds.sort(compareDecimalNodeIds);
}

function buildNameGroup(seedNodeId, state, resolvedNames) {
  const nameIndex = state.seedNameIndexes.get(seedNodeId);
  if (nameIndex == null) {
    return {
      'seed_node_id': seedNodeId,
      'object_name': null,
      'name_index': null,
      'same_name_total_node_count': 0,
      'same_name_node_ids': [],
      error: 'seed_node_not_found',
    };
  }
  return {
    'seed_node_id': seedNodeId,
    'object_name': resolvedNames.get(nameIndex) ?? null,
    'name_index': nameIndex,
    'same_name_total_node_count': state.nameIndexCounts.get(nameIndex) || 0,
    'same_name_node_ids': findSameNameNodeIds(state.linkableNodeNameIndexes, nameIndex),
    error: null,
  };
}

async function loadNameGroupMetadata(snapshotPath, seedNodeIds, objectIdMap) {
  const state = {
    objectNodeIds: new Set(Object.values(objectIdMap).map(normalizeNodeId)),
    seedNodeIds: new Set(seedNodeIds),
    seedNameIndexes: new Map(),
    linkableNodeNameIndexes: new Map(),
    nameIndexCounts: new Map(),
  };
  console.log(`[name] Scanning heap nodes for ${seedNodeIds.length} seed node id(s)`);
  await scanHeapNodes(snapshotPath, node => recordHeapNodeNameMetadata(node, state));
  const missingSeeds = seedNodeIds.filter(nodeId => !state.seedNameIndexes.has(nodeId));
  if (missingSeeds.length > 0) {
    console.warn(`[name] Seed node id(s) not found in nodes array: ${missingSeeds.join(', ')}`);
  }
  const resolvedNames = await loadStringIndexes(snapshotPath, new Set(state.seedNameIndexes.values()));
  const groups = new Map();
  for (const seedNodeId of seedNodeIds) {
    groups.set(seedNodeId, buildNameGroup(seedNodeId, state, resolvedNames));
  }
  return groups;
}

function emitHeapNode(fields, visit) {
  visit({
    typeIndex: fields[0],
    nameIndex: fields[1],
    id: normalizeNodeId(fields[2]),
    selfSize: fields[3],
    edgeCount: fields[4],
  });
  fields.length = 0;
}

function consumeHeapNodeByte(byte, state, visit) {
  if (byte >= 48 && byte <= 57) {
    state.currentNumber += String.fromCharCode(byte);
    return false;
  }
  if (byte !== 44 && byte !== 93) {
    return false;
  }
  if (state.currentNumber) {
    state.fields.push(Number(state.currentNumber));
    state.currentNumber = '';
    if (state.fields.length === 8) {
      emitHeapNode(state.fields, visit);
    }
  }
  return byte === 93;
}

function scanHeapNodeChunk(chunk, state, visit) {
  for (const byte of chunk) {
    if (consumeHeapNodeByte(byte, state, visit)) {
      return true;
    }
  }
  return false;
}

async function scanHeapNodes(snapshotPath, visit) {
  const markerOffset = await findMarkerFromStart(snapshotPath, nodesMarker);
  if (markerOffset < 0) {
    throw new Error(`nodes array not found in ${snapshotPath}`);
  }

  const startOffset = markerOffset + nodesMarker.length;
  const handle = await fs.open(snapshotPath, 'r');
  try {
    const stat = await handle.stat();
    let position = startOffset;
    const state = { currentNumber: '', fields: [] };
    while (position < stat.size) {
      const readLength = Math.min(searchChunkSize, stat.size - position);
      const chunk = Buffer.allocUnsafe(readLength);
      await handle.read(chunk, 0, readLength, position);
      if (scanHeapNodeChunk(chunk, state, visit)) {
        return;
      }
      position += readLength;
    }
  } finally {
    await handle.close();
  }

  throw new Error('Unterminated nodes array');
}

function finishHeapString(state, wanted, result, maxIndex) {
  state.stringIndex += 1;
  if (wanted.has(state.stringIndex)) {
    const encoded = Buffer.from(state.encodedBytes).toString('utf8');
    result.set(state.stringIndex, JSON.parse(`"${encoded}"`));
  }
  state.inString = false;
  return result.size === wanted.size || state.stringIndex >= maxIndex;
}

function consumeHeapStringByte(byte, state, wanted, result, maxIndex) {
  if (!state.inString) {
    if (byte === 34) {
      state.inString = true;
      state.escaped = false;
      state.encodedBytes = [];
    }
    return byte === 93;
  }
  if (state.escaped) {
    state.encodedBytes.push(byte);
    state.escaped = false;
    return false;
  }
  if (byte === 92) {
    state.encodedBytes.push(byte);
    state.escaped = true;
    return false;
  }
  if (byte === 34) {
    return finishHeapString(state, wanted, result, maxIndex);
  }
  state.encodedBytes.push(byte);
  return false;
}

function scanHeapStringChunk(chunk, state, wanted, result, maxIndex) {
  for (const byte of chunk) {
    if (consumeHeapStringByte(byte, state, wanted, result, maxIndex)) {
      return true;
    }
  }
  return false;
}

async function loadStringIndexes(snapshotPath, indexes) {
  const wanted = new Set(indexes);
  const result = new Map();
  if (wanted.size === 0) {
    return result;
  }
  const maxIndex = Math.max(...wanted);
  const markerOffset = await findMarkerFromStart(snapshotPath, stringsMarker);
  if (markerOffset < 0) {
    throw new Error(`strings array not found in ${snapshotPath}`);
  }

  const handle = await fs.open(snapshotPath, 'r');
  try {
    const stat = await handle.stat();
    let position = markerOffset + stringsMarker.length;
    const state = { stringIndex: -1, inString: false, escaped: false, encodedBytes: [] };
    while (position < stat.size) {
      const readLength = Math.min(searchChunkSize, stat.size - position);
      const chunk = Buffer.allocUnsafe(readLength);
      await handle.read(chunk, 0, readLength, position);

      if (scanHeapStringChunk(chunk, state, wanted, result, maxIndex)) {
        return result;
      }
      position += readLength;
    }
  } finally {
    await handle.close();
  }

  throw new Error('Unterminated strings array');
}

function consumeJsonStringCharacter(character, state) {
  if (state.escaped) {
    state.escaped = false;
  } else if (character === '\\') {
    state.escaped = true;
  } else if (character === '"') {
    state.inString = false;
  }
}

function consumeBalancedJsonCharacter(character, state) {
  if (state.inString) {
    consumeJsonStringCharacter(character, state);
    return false;
  }
  if (character === '"') {
    state.inString = true;
  } else if (character === '{') {
    state.depth += 1;
  } else if (character === '}') {
    state.depth -= 1;
    return state.depth === 0;
  }
  return false;
}

function extractBalancedJsonObject(text, start) {
  const state = { depth: 0, inString: false, escaped: false };
  for (let i = start; i < text.length; i += 1) {
    if (consumeBalancedJsonCharacter(text[i], state)) {
      return text.slice(start, i + 1);
    }
  }
  throw new Error('Unterminated objectIdMap JSON object');
}

function buildNodeAddressLookup(objectIdMap, nodeIds) {
  const wanted = new Set(nodeIds);
  const nodeAddresses = new Map(nodeIds.map(id => [id, []]));

  for (const [hexAddress, rawNodeId] of Object.entries(objectIdMap)) {
    const nodeId = normalizeNodeId(rawNodeId);
    if (!wanted.has(nodeId)) {
      continue;
    }
    nodeAddresses.get(nodeId).push({
      'native_address_hex': normalizeHexAddress(hexAddress),
      'native_address_decimal': BigInt(hexAddress).toString(10),
    });
  }

  for (const addresses of nodeAddresses.values()) {
    addresses.sort((a, b) => a.native_address_decimal.localeCompare(b.native_address_decimal));
  }

  return nodeAddresses;
}

function normalizeHexAddress(value) {
  const s = String(value).trim();
  if (/^0x[0-9a-f]+$/iu.test(s)) {
    return `0x${s.slice(2).toUpperCase()}`;
  }
  const raw = BigInt(s).toString(16).toUpperCase();
  return `0x${raw.length % 2 === 0 ? raw : `0${raw}`}`;
}

async function analyze(inputs) {
  const { DatabaseSync: databaseSyncClass } = await import('node:sqlite');
  console.log(`[1/5] Loading objectIdMap from ${inputs.snapshot}`);
  const objectIdMap = await loadObjectIdMap(inputs.snapshot);
  let nameGroups = null;
  let nodeAddresses = null;

  if (inputs.groupByName) {
    nameGroups = await loadNameGroupMetadata(inputs.snapshot, inputs.nodeIds, objectIdMap);
    const expandedNodeIds = [...new Set(
      [...nameGroups.values()].flatMap(group => group.same_name_node_ids),
    )];
    console.log(`[name] Expanded ${inputs.nodeIds.length} seed node id(s) to ${expandedNodeIds.length} linkable same-name node id(s)`);
    nodeAddresses = buildNodeAddressLookup(objectIdMap, expandedNodeIds);
  } else {
    nodeAddresses = buildNodeAddressLookup(objectIdMap, inputs.nodeIds);
  }

  const addressToNodeRefs = buildAddressToNodeRefs(nodeAddresses);

  console.log(`[2/5] Opening native hook db ${inputs.nativeHookDb}`);
  const db = new databaseSyncClass(inputs.nativeHookDb, { readOnly: true });
  try {
    db.exec('PRAGMA query_only = ON');
    const latestEvents = scanLatestEvents(db, addressToNodeRefs);
    const framesByStackId = loadFramesForEvents(db, latestEvents);
    if (inputs.groupByName) {
      return buildNameGroupedReport(inputs, objectIdMap, nameGroups, nodeAddresses, latestEvents, framesByStackId);
    }
    return buildReport(inputs, objectIdMap, nodeAddresses, latestEvents, framesByStackId);
  } finally {
    db.close();
  }
}

function buildAddressToNodeRefs(nodeAddresses) {
  const addressToNodeRefs = new Map();
  for (const [nodeId, addresses] of nodeAddresses) {
    for (const address of addresses) {
      const refs = addressToNodeRefs.get(address.native_address_decimal) || [];
      refs.push({ 'node_id': nodeId, ...address });
      addressToNodeRefs.set(address.native_address_decimal, refs);
    }
  }
  return addressToNodeRefs;
}

function scanLatestEvents(db, addressToNodeRefs) {
  const latest = new Map();
  if (addressToNodeRefs.size === 0) {
    console.log('[3/5] No native addresses found for requested node ids; skipping event scan');
    return latest;
  }

  console.log(`[3/5] Scanning native_hook_event for ${addressToNodeRefs.size} native address(es)`);
  const stmt = db.prepare(`
    SELECT id, timestamp, event_type, pid, tid, addr, type, size, tag,
           thread_name_id, call_stack_id, node_type, node_id
    FROM native_hook_event
    WHERE addr IS NOT NULL
  `);
  stmt.setReadBigInts(true);

  let scanned = 0;
  let matched = 0;
  for (const row of stmt.iterate()) {
    scanned += 1;
    if (!addressToNodeRefs.has(row.addr)) {
      continue;
    }
    matched += 1;
    const previous = latest.get(row.addr);
    if (
      previous == null ||
      row.timestamp > previous.timestamp ||
      (row.timestamp === previous.timestamp && row.id > previous.id)
    ) {
      latest.set(row.addr, row);
    }
  }

  console.log(`[3/5] Scanned ${scanned} event row(s), matched ${matched}, latest addresses ${latest.size}`);
  return latest;
}

function loadFramesForEvents(db, latestEvents) {
  console.log('[4/5] Loading call stack frames');
  const framesByStackId = new Map();
  const stackIds = new Set();
  for (const event of latestEvents.values()) {
    if (event.call_stack_id != null) {
      stackIds.add(String(event.call_stack_id));
    }
  }

  const stmt = db.prepare(`
    SELECT cs.frame_sn, cs.frame_id,
           fd.ip, fd.sp, fd.offset, fd.symbol_offset,
           fd.symbol_name_id, fd.file_path_id,
           sd.name AS symbol_name,
           pd.name AS file_path
    FROM native_hook_call_stack cs
    LEFT JOIN native_hook_frame_detail fd ON fd.id = cs.frame_id
    LEFT JOIN native_hook_dict sd ON sd.id = fd.symbol_name_id AND sd.type = 'SymbolName'
    LEFT JOIN native_hook_dict pd ON pd.id = fd.file_path_id AND pd.type = 'FilePath'
    WHERE cs.stack_id = ?
    ORDER BY cs.frame_sn ASC
  `);
  stmt.setReadBigInts(true);

  for (const stackId of stackIds) {
    const frames = [];
    for (const row of stmt.iterate(stackId)) {
      frames.push({
        'frame_sn': row.frame_sn,
        'frame_id': row.frame_id,
        ip: row.ip,
        'ip_hex': formatHex(row.ip),
        sp: row.sp,
        offset: row.offset,
        'symbol_offset': row.symbol_offset,
        'symbol_name_id': row.symbol_name_id,
        'file_path_id': row.file_path_id,
        'symbol_name': row.symbol_name || '',
        'file_path': row.file_path || '',
      });
    }
    framesByStackId.set(stackId, frames);
  }

  console.log(`[4/5] Loaded frame data for ${framesByStackId.size} call stack(s)`);
  return framesByStackId;
}

function buildNativeAddressReport(address, latestEvents, framesByStackId) {
  const event = latestEvents.get(address.native_address_decimal) || null;
  if (!event) {
    return {
      ...address,
      event: null,
      'call_stack_id': null,
      frames: [],
      error: 'no_native_event_match',
    };
  }
  const stackId = String(event.call_stack_id);
  const frames = framesByStackId.get(stackId) || [];
  return {
    ...address,
    event,
    'call_stack_id': stackId,
    frames,
    error: frames.length === 0 ? 'no_call_stack_frames' : null,
  };
}

function buildNodeIdReportResult(nodeId, nodeAddresses, latestEvents, framesByStackId) {
  const addresses = nodeAddresses.get(nodeId) || [];
  const nativeAddresses = addresses.map(address =>
    buildNativeAddressReport(address, latestEvents, framesByStackId));
  return {
    'node_id': nodeId,
    'native_addresses': nativeAddresses,
    event: null,
    'call_stack_id': null,
    frames: [],
    error: addresses.length === 0 ? 'no_object_id_map_match' : null,
  };
}

function buildNodeIdReportMetadata(inputs, objectIdMap, nodeAddresses, results) {
  const matchedAddressCount = results.reduce(
    (sum, item) => sum + item.native_addresses.filter(address => address.event != null).length,
    0,
  );
  return {
    mode: 'node_id',
    'generated_at': new Date().toISOString(),
    snapshot: inputs.snapshot,
    'native_hook_db': inputs.nativeHookDb,
    'node_ids': inputs.nodeIds,
    'object_id_map_entries': Object.keys(objectIdMap).length,
    'requested_node_count': inputs.nodeIds.length,
    'native_address_count': [...nodeAddresses.values()].reduce((sum, list) => sum + list.length, 0),
    'matched_native_address_count': matchedAddressCount,
  };
}

function buildReport(inputs, objectIdMap, nodeAddresses, latestEvents, framesByStackId) {
  console.log('[5/5] Building report payload');
  const results = inputs.nodeIds.map(nodeId =>
    buildNodeIdReportResult(nodeId, nodeAddresses, latestEvents, framesByStackId));
  return {
    metadata: buildNodeIdReportMetadata(inputs, objectIdMap, nodeAddresses, results),
    results,
  };
}

function buildMissingNameGroupResult(seedNodeId, group, clusterSources) {
  return {
    'seed_node_id': seedNodeId,
    'cluster_sources': clusterSources,
    'object_name': group?.object_name ?? null,
    'name_index': group?.name_index ?? null,
    'same_name_total_node_count': group?.same_name_total_node_count || 0,
    'same_name_linkable_node_count': 0,
    'same_name_node_count': 0,
    'native_address_count': 0,
    'matched_native_address_count': 0,
    'candidate_stack_count': 0,
    'top_stack': null,
    'top_stacks': [],
    error: group?.error || 'seed_node_not_found',
  };
}

function createNameGroupStackBucket(event, frames) {
  return {
    count: 0,
    'node_ids': new Set(),
    'native_addresses': [],
    'call_stack_ids': new Set(),
    'latest_event': event,
    frames,
  };
}

function updateNameGroupStackBucket(bucket, nodeId, address, event, stackId, frames) {
  bucket.count += 1;
  bucket.node_ids.add(nodeId);
  bucket.native_addresses.push({ 'node_id': nodeId, ...address, event, 'call_stack_id': stackId });
  bucket.call_stack_ids.add(stackId);
  if (event.timestamp > bucket.latest_event.timestamp) {
    bucket.latest_event = event;
  }
  if (bucket.frames.length === 0 && frames.length > 0) {
    bucket.frames = frames;
  }
}

function collectNodeNameGroupStacks(nodeId, addresses, context) {
  for (const address of addresses) {
    const event = context.latestEvents.get(address.native_address_decimal);
    if (!event) {
      continue;
    }
    context.matchedAddressCount += 1;
    const stackId = String(event.call_stack_id);
    const frames = context.framesByStackId.get(stackId) || [];
    const signature = buildStackSignature(frames, stackId);
    const bucket = context.stackBuckets.get(signature) ||
      createNameGroupStackBucket(event, frames);
    context.stackBuckets.set(signature, bucket);
    updateNameGroupStackBucket(bucket, nodeId, address, event, stackId, frames);
  }
}

function collectNameGroupStacks(group, nodeAddresses, latestEvents, framesByStackId) {
  const context = {
    latestEvents, framesByStackId, stackBuckets: new Map(), matchedAddressCount: 0,
  };
  let nativeAddressCount = 0;
  for (const nodeId of group.same_name_node_ids) {
    const addresses = nodeAddresses.get(nodeId) || [];
    nativeAddressCount += addresses.length;
    collectNodeNameGroupStacks(nodeId, addresses, context);
  }
  return {
    stackBuckets: context.stackBuckets,
    matchedAddressCount: context.matchedAddressCount,
    nativeAddressCount,
  };
}

function compareNativeAddressRecords(a, b) {
  return compareDecimalNodeIds(a.native_address_decimal, b.native_address_decimal);
}

function serializeNameGroupStackBucket(bucket) {
  return {
    count: bucket.count,
    'node_ids': [...bucket.node_ids].sort(compareDecimalNodeIds),
    'native_addresses': bucket.native_addresses.sort(compareNativeAddressRecords),
    'call_stack_ids': [...bucket.call_stack_ids].sort(compareDecimalNodeIds),
    'latest_event': bucket.latest_event,
    frames: bucket.frames,
  };
}

function compareNameGroupStackSummaries(a, b) {
  if (b.count !== a.count) {
    return b.count - a.count;
  }
  if (b.latest_event.timestamp !== a.latest_event.timestamp) {
    return b.latest_event.timestamp > a.latest_event.timestamp ? 1 : -1;
  }
  return a.call_stack_ids[0].localeCompare(b.call_stack_ids[0]);
}

function buildNameGroupedResult(seedNodeId, inputs, nameGroups, analysisData) {
  const group = nameGroups.get(seedNodeId);
  const clusterSources = inputs.clusterSourcesByNodeId?.get(seedNodeId) || [];
  if (!group || group.error) {
    return buildMissingNameGroupResult(seedNodeId, group, clusterSources);
  }
  const collected = collectNameGroupStacks(
    group, analysisData.nodeAddresses, analysisData.latestEvents, analysisData.framesByStackId,
  );
  const stackSummaries = [...collected.stackBuckets.values()]
    .map(serializeNameGroupStackBucket)
    .sort(compareNameGroupStackSummaries);
  return {
    'seed_node_id': seedNodeId,
    'cluster_sources': clusterSources,
    'object_name': group.object_name,
    'name_index': group.name_index,
    'same_name_total_node_count': group.same_name_total_node_count,
    'same_name_linkable_node_count': group.same_name_node_ids.length,
    'same_name_node_count': group.same_name_node_ids.length,
    'same_name_node_ids': group.same_name_node_ids,
    'native_address_count': collected.nativeAddressCount,
    'matched_native_address_count': collected.matchedAddressCount,
    'candidate_stack_count': stackSummaries.length,
    'top_stack': stackSummaries[0] || null,
    'top_stacks': stackSummaries.slice(0, 3),
    error: stackSummaries.length === 0 ? 'no_stack_for_same_name_nodes' : null,
  };
}

function buildNameGroupedMetadata(inputs, objectIdMap, results) {
  return {
    mode: inputs.clusterJson ? 'cluster_group_by_name' : 'group_by_name',
    'generated_at': new Date().toISOString(),
    snapshot: inputs.snapshot,
    'native_hook_db': inputs.nativeHookDb,
    'cluster_json': inputs.clusterJson || null,
    'node_ids': inputs.nodeIds,
    'cluster_seed_count': inputs.clusterSeeds?.length || 0,
    'cluster_source_count': [...(inputs.clusterSourcesByNodeId?.values() || [])]
      .reduce((sum, sources) => sum + sources.length, 0),
    'object_id_map_entries': Object.keys(objectIdMap).length,
    'requested_node_count': inputs.nodeIds.length,
    'native_address_count': results.reduce((sum, item) => sum + item.native_address_count, 0),
    'matched_native_address_count': results.reduce(
      (sum, item) => sum + item.matched_native_address_count, 0,
    ),
  };
}

function buildNameGroupedReport(inputs, objectIdMap, nameGroups, nodeAddresses, latestEvents, framesByStackId) {
  console.log('[5/5] Building name-grouped report payload');
  const analysisData = { nodeAddresses, latestEvents, framesByStackId };
  const results = inputs.nodeIds.map(seedNodeId =>
    buildNameGroupedResult(seedNodeId, inputs, nameGroups, analysisData));
  return { metadata: buildNameGroupedMetadata(inputs, objectIdMap, results), results };
}

function buildStackSignature(frames, fallbackStackId) {
  if (!frames || frames.length === 0) {
    return `call_stack_id:${fallbackStackId}`;
  }
  return frames
    .map(frame => [
      formatValue(frame.symbol_name_id),
      formatValue(frame.file_path_id),
      formatValue(frame.symbol_offset),
      frame.symbol_name || '',
      frame.file_path || '',
    ].join(':'))
    .join('|');
}

function formatHex(value) {
  if (value == null) {
    return null;
  }
  try {
    return `0x${BigInt(value).toString(16)}`;
  } catch {
    return null;
  }
}

function formatValue(value) {
  if (value == null) {
    return '';
  }
  if (typeof value === 'bigint') {
    return value.toString();
  }
  return String(value);
}

function formatBytes(value, fallbackText = '') {
  if (fallbackText) {
    return fallbackText;
  }
  if (value == null || Number.isNaN(Number(value))) {
    return '';
  }
  const bytes = Number(value);
  if (bytes >= 1024 * 1024) {
    return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
  }
  if (bytes >= 1024) {
    return `${(bytes / 1024).toFixed(2)} KB`;
  }
  return `${bytes} B`;
}

function formatFrame(frame, index) {
  const ip = frame.ip_hex || '';
  const file = frame.file_path || '';
  const symbol = frame.symbol_name || '';
  const symbolOffset =
    frame.symbol_offset != null && BigInt(frame.symbol_offset) !== 0n
      ? `+0x${BigInt(frame.symbol_offset).toString(16)}`
      : '';

  if (file && symbol) {
    return `   #${String(index).padStart(2, '0')} ${ip} ${file}(${symbol}${symbolOffset})`;
  }
  if (symbol) {
    return `   #${String(index).padStart(2, '0')} ${ip} ${symbol}${symbolOffset}`;
  }
  return `   #${String(index).padStart(2, '0')} ${ip}`;
}

function appendNodeIdReportMetadata(lines, report) {
  lines.push(`- Mode: ${report.metadata.mode}`);
  lines.push(`- Snapshot: ${report.metadata.snapshot}`);
  lines.push(`- Native hook DB: ${report.metadata.native_hook_db}`);
  lines.push(`- Generated at: ${report.metadata.generated_at}`);
  lines.push(`- Requested node ids: ${report.metadata.node_ids.join(', ')}`);
  lines.push(`- objectIdMap entries: ${report.metadata.object_id_map_entries}`);
  lines.push(`- Native addresses found: ${report.metadata.native_address_count}`);
  lines.push(`- Native addresses matched to events: ${report.metadata.matched_native_address_count}`);
  lines.push('');
}

function appendStackFrames(lines, frames, emptyText = '(no frames)') {
  lines.push('```text');
  if (frames.length === 0) {
    lines.push(emptyText);
  } else {
    frames.forEach((frame, index) => lines.push(formatFrame(frame, index)));
  }
  lines.push('```', '');
}

function appendNativeAddressMarkdown(lines, address) {
  lines.push(`### ${address.native_address_hex} (${address.native_address_decimal})`, '');
  if (address.error && !address.event) {
    lines.push(`- error: ${address.error}`, '');
    return;
  }
  const event = address.event;
  lines.push(`- event id: ${formatValue(event.id)}`);
  lines.push(`- timestamp: ${formatValue(event.timestamp)}`);
  lines.push(`- event_type: ${formatValue(event.event_type)}`);
  lines.push(`- pid/tid: ${formatValue(event.pid)}/${formatValue(event.tid)}`);
  lines.push(`- size: ${formatValue(event.size)}`);
  lines.push(`- call_stack_id: ${formatValue(address.call_stack_id)}`);
  if (address.error) {
    lines.push(`- error: ${address.error}`);
  }
  lines.push('');
  appendStackFrames(lines, address.frames);
}

function appendNodeIdResultMarkdown(lines, result) {
  lines.push(`## Node ${result.node_id}`, '');
  if (result.error) {
    lines.push(`- error: ${result.error}`, '');
    return;
  }
  for (const address of result.native_addresses) {
    appendNativeAddressMarkdown(lines, address);
  }
}

function renderMarkdown(report) {
  if (report.metadata.mode === 'cluster_group_by_name') {
    return renderClusterGroupedMarkdown(report);
  }
  if (report.metadata.mode === 'group_by_name') {
    return renderNameGroupedMarkdown(report);
  }
  const lines = ['# Node ID Native Stack Report', ''];
  appendNodeIdReportMetadata(lines, report);
  report.results.forEach(result => appendNodeIdResultMarkdown(lines, result));
  return `${lines.join('\n')}\n`;
}

function clusterCategoryText(category) {
  if (category === 'business') {
    return '业务对象';
  }
  if (category === 'common') {
    return '公共对象';
  }
  return category || '聚类对象';
}

function renderClusterSourceTitle(source) {
  return `${clusterCategoryText(source.category)} Top${formatValue(source.rank)}`;
}

function renderClusterReferenceChain(lines, source) {
  const entries = Array.isArray(source.path_entries) ? source.path_entries : [];
  if (entries.length === 0) {
    lines.push('  (无引用链)');
    return;
  }

  entries.forEach((entry, index) => {
    const isLast = index === entries.length - 1;
    const prefix = index === 0 ? '  * ' : (isLast ? '  `- ' : '  |- ');
    const size = formatBytes(entry.retained_size, entry.retained_size_text);
    const sizeText = size ? ` [${size}]` : '';
    lines.push(`${prefix}${entry.name}${sizeText} 距离 ${formatValue(entry.distance)}`);
  });
}

function markdownCell(value) {
  const text = formatValue(value);
  return (text || '-').replace(/\r?\n/g, '<br>').replace(/\|/g, '\\|');
}

function pushKeyValueTable(lines, rows) {
  lines.push('| 项目 | 内容 |');
  lines.push('| --- | --- |');
  for (const [key, value] of rows) {
    lines.push(`| ${markdownCell(key)} | ${markdownCell(value)} |`);
  }
  lines.push('');
}

function appendClusterGroupedOverview(lines, report) {
  lines.push('## 总览');
  lines.push('');
  pushKeyValueTable(lines, [
    ['快照文件', report.metadata.snapshot],
    ['Native Hook 数据库', report.metadata.native_hook_db],
    ['聚类 JSON', report.metadata.cluster_json],
    ['生成时间', report.metadata.generated_at],
    ['distance=0 聚类来源数', report.metadata.cluster_source_count],
    ['报告对象数', report.results.length],
    ['objectIdMap 条目数', report.metadata.object_id_map_entries],
    ['Native 栈展示规则', '每个对象最多展示出现次数最高的 Top 3 调用栈'],
  ]);
}

function getClusterTopStacks(result) {
  if (Array.isArray(result.top_stacks)) {
    return result.top_stacks;
  }
  return result.top_stack ? [result.top_stack] : [];
}

function appendClusterResultHeader(lines, result, index, total, titleName, sourceLabels) {
  if (index > 0) {
    lines.push('---');
    lines.push('');
  }
  lines.push(`## 对象 ${index + 1}/${total}: ${titleName}`);
  lines.push('');
  if (sourceLabels) {
    lines.push(`> 聚类来源: ${sourceLabels}`);
    lines.push('');
  }
}

function appendClusterResultOverview(lines, result, topStacks) {
  const stackStatus = result.error
    ? `未关联到可展示栈: ${result.error}`
    : `可展示 Top 栈数: ${topStacks.length}`;
  lines.push('### 对象概览');
  lines.push('');
  pushKeyValueTable(lines, [
    ['同名对象总数', result.same_name_total_node_count],
    ['可关联同名对象数', result.same_name_linkable_node_count],
    ['候选调用栈数', result.candidate_stack_count],
    ['Native 关联状态', stackStatus],
  ]);
}

function appendClusterSourceMarkdown(lines, source, titleName) {
  lines.push(`#### ${renderClusterSourceTitle(source)}`);
  lines.push('');
  pushKeyValueTable(lines, [
    ['distance=0 对象', source.object_name || titleName],
    ['聚类对象数量', formatValue(source.cluster_count)],
    ['保留大小', formatBytes(source.cluster_retained_size, source.cluster_retained_size_text)],
    ['堆占比', source.heap_percent != null ? `${formatValue(source.heap_percent)}%` : ''],
    ['根节点类型', source.root_type || ''],
    ['来源分组', source.cluster_group_names?.length ? source.cluster_group_names.join(', ') : ''],
  ]);
  lines.push('引用链:');
  renderClusterReferenceChain(lines, source);
  lines.push('');
}

function appendClusterTopStackMarkdown(lines, top, topIndex) {
  lines.push(`#### Top ${topIndex + 1}: 出现 ${top.count} 次`);
  lines.push('');
  pushKeyValueTable(lines, [
    ['调用栈 ID', top.call_stack_ids.join(', ')],
    ['最新时间戳', top.latest_event?.timestamp],
    ['最新事件类型', top.latest_event?.event_type],
    ['栈帧数量', top.frames.length],
  ]);
  appendStackFrames(lines, top.frames, '(无栈帧)');
}

function appendClusterGroupedResult(lines, result, index, total) {
  const sources = Array.isArray(result.cluster_sources) ? result.cluster_sources : [];
  const sourceLabels = sources.map(renderClusterSourceTitle).join(', ');
  const titleName = result.object_name || sources[0]?.object_name || '(未知对象)';
  const topStacks = getClusterTopStacks(result);
  appendClusterResultHeader(lines, result, index, total, titleName, sourceLabels);
  appendClusterResultOverview(lines, result, topStacks);
  if (sources.length > 0) {
    lines.push('### 聚类来源与引用链');
    lines.push('');
  }
  for (const source of sources) {
    appendClusterSourceMarkdown(lines, source, titleName);
  }
  lines.push('### Native Top 3 调用栈');
  lines.push('');
  if (result.error || topStacks.length === 0) {
    lines.push(`- 未关联到可展示栈: ${result.error || 'no_top_stack'}`);
    lines.push('');
    return;
  }
  topStacks.slice(0, 3).forEach((top, topIndex) => {
    appendClusterTopStackMarkdown(lines, top, topIndex);
  });
}

function renderClusterGroupedMarkdown(report) {
  const lines = ['# Heap 聚类与 Native 调用栈关联报告', ''];
  appendClusterGroupedOverview(lines, report);
  report.results.forEach((result, index) => {
    appendClusterGroupedResult(lines, result, index, report.results.length);
  });
  return `${lines.join('\n')}\n`;
}

function appendNameGroupedMetadata(lines, report) {
  lines.push(`- Mode: ${report.metadata.mode}`);
  lines.push(`- Snapshot: ${report.metadata.snapshot}`);
  lines.push(`- Native hook DB: ${report.metadata.native_hook_db}`);
  if (report.metadata.cluster_json) {
    lines.push(`- Cluster JSON: ${report.metadata.cluster_json}`);
  }
  lines.push(`- Generated at: ${report.metadata.generated_at}`);
  lines.push(`- Seed node ids: ${report.metadata.node_ids.join(', ')}`);
  if (report.metadata.cluster_json) {
    lines.push(`- Cluster distance=0 source count: ${report.metadata.cluster_source_count}`);
  }
  lines.push(`- objectIdMap entries: ${report.metadata.object_id_map_entries}`);
  lines.push(`- Native addresses found: ${report.metadata.native_address_count}`);
  lines.push(`- Native addresses matched to events: ${report.metadata.matched_native_address_count}`);
  lines.push('');
}

function appendNameGroupClusterSources(lines, result) {
  const sources = Array.isArray(result.cluster_sources) ? result.cluster_sources : [];
  if (sources.length === 0) {
    return;
  }
  lines.push('- cluster sources:');
  for (const source of sources) {
    const groups = source.cluster_group_names?.length
      ? ` groups=${source.cluster_group_names.join(', ')}`
      : '';
    const summary = `  - ${source.category} Top${source.rank}: ` +
      `count=${formatValue(source.cluster_count)} ` +
      `retained=${formatValue(source.cluster_retained_size)}${groups}`;
    lines.push(summary);
  }
}

function appendNameGroupedSummary(lines, result) {
  if (result.object_name != null) {
    lines.push(`- object name: ${result.object_name}`);
  }
  if (result.name_index != null) {
    lines.push(`- name index: ${result.name_index}`);
  }
  lines.push(`- same-name total node count: ${result.same_name_total_node_count}`);
  lines.push(`- same-name linkable node count: ${result.same_name_linkable_node_count}`);
  lines.push(`- native addresses found: ${result.native_address_count}`);
  lines.push(`- native addresses matched to events: ${result.matched_native_address_count}`);
  lines.push(`- candidate stack count: ${result.candidate_stack_count}`);
}

function appendNativeAddresses(lines, addresses) {
  lines.push('- native addresses:');
  for (const address of addresses) {
    const addressText = `  - node ${address.node_id}: ${address.native_address_hex} ` +
      `(${address.native_address_decimal}), event ${formatValue(address.event.id)}, ` +
      `timestamp ${formatValue(address.event.timestamp)}`;
    lines.push(addressText);
  }
}

function appendNameGroupTopStack(lines, top) {
  lines.push('');
  lines.push('### Top Stack');
  lines.push('');
  lines.push(`- occurrence count: ${top.count}`);
  lines.push(`- node ids: ${top.node_ids.join(', ')}`);
  lines.push(`- call_stack_ids: ${top.call_stack_ids.join(', ')}`);
  lines.push(`- latest timestamp: ${formatValue(top.latest_event.timestamp)}`);
  lines.push(`- latest event_type: ${formatValue(top.latest_event.event_type)}`);
  appendNativeAddresses(lines, top.native_addresses);
  lines.push('');
  appendStackFrames(lines, top.frames);
}

function appendNameGroupedResult(lines, result) {
  lines.push(`## Seed Node ${result.seed_node_id}`);
  lines.push('');
  appendNameGroupClusterSources(lines, result);
  appendNameGroupedSummary(lines, result);
  if (result.error || !result.top_stack) {
    lines.push(`- error: ${result.error || 'no_top_stack'}`);
    lines.push('');
    return;
  }
  appendNameGroupTopStack(lines, result.top_stack);
}

function renderNameGroupedMarkdown(report) {
  const lines = ['# Node Name Top Native Stack Report', ''];
  appendNameGroupedMetadata(lines, report);
  for (const result of report.results) {
    appendNameGroupedResult(lines, result);
  }
  return `${lines.join('\n')}\n`;
}

function jsonReplacer(ignoredKey, value) {
  if (typeof value === 'bigint') {
    return value.toString();
  }
  return value;
}

async function writeOutputs(inputs, report) {
  await fs.mkdir(inputs.outDir, { recursive: true });
  const base = path.basename(inputs.snapshot, path.extname(inputs.snapshot));
  const suffix = inputs.clusterJson ? 'cluster-native-stacks' : 'node-native-stacks';
  const jsonPath = path.join(inputs.outDir, `${base}.${suffix}.json`);
  const mdPath = path.join(inputs.outDir, `${base}.${suffix}.md`);

  await fs.writeFile(jsonPath, `${JSON.stringify(report, jsonReplacer, 2)}\n`, 'utf8');
  await fs.writeFile(mdPath, `\uFEFF${renderMarkdown(report)}`, 'utf8');

  return { jsonPath, mdPath };
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.help) {
    console.log(usage());
    return;
  }

  const inputs = await resolveInputs(opts);
  const report = await analyze(inputs);
  const outputs = await writeOutputs(inputs, report);

  console.log(`Markdown report: ${outputs.mdPath}`);
  console.log(`JSON report: ${outputs.jsonPath}`);
}

main().catch(error => {
  console.error(`ERROR: ${error.message}`);
  process.exitCode = 1;
});
