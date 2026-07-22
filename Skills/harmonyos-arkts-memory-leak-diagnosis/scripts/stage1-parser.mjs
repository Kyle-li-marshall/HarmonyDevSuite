#!/usr/bin/env node
/**
 * stage1-parser.mjs
 * 两阶段管线：将 meminsight 文本输出解析为标准化的 stage1Output JSON。
 *
 * 用法：
 *   # Step 1 — 解析 tags top30 输出，生成 intermediate.json
 *   node stage1-parser.mjs --step=1 <ark-x-output.txt> <intermediate.json> <snapshotFile>
 *
 *   # Step 2 — 读取 intermediate.json + pathPrefix 输出，生成最终 stage1_output.json
 *   node stage1-parser.mjs --step=2 <intermediate.json> <ark-x-output-pathprefix.txt> <stage1_output.json> <projectPath> <snapshotFile> <sourceMapUrl>
 */

import fs from 'fs';
import { resolveNode } from './sourcemap-core.mjs';

/* ───────── 工具函数 ───────── */

function parseSize(valueStr, unitStr) {
  const value = parseFloat(valueStr);
  const unit = (unitStr || '').toUpperCase();
  if (unit === 'KB') return Math.round(value * 1024);
  if (unit === 'MB') return Math.round(value * 1024 * 1024);
  if (unit === 'GB') return Math.round(value * 1024 * 1024 * 1024);
  return Math.round(value);
}

function parseIndexBlock(block) {
  const shortestPathMatch = block.match(/ShortestPath:\s*([^,\n]+)/);
  const countMatch = block.match(/Count:\s*(\d+)/);
  const retainedMatch = block.match(/Retained Size:\s*([\d.]+)\s*(\w*)/);
  const retainedPercentMatch = block.match(/RetainedSizeTotalHeapPercent:\s*([\d.]+)%/);
  const shallowMatch = block.match(/Shallow Size:\s*([\d.]+)\s*(\w*)/);

  return {
    shortestPath: shortestPathMatch ? shortestPathMatch[1].trim() : '',
    count: countMatch ? parseInt(countMatch[1], 10) : 0,
    retainedSize: retainedMatch ? parseSize(retainedMatch[1], retainedMatch[2]) : 0,
    retainedSizePercent: retainedPercentMatch ? parseFloat(retainedPercentMatch[1]) : 0,
    shallowSize: shallowMatch ? parseSize(shallowMatch[1], shallowMatch[2]) : 0
  };
}

function extractAllTopChains(text) {
  const sectionMatch = text.match(/Name:-Type:-Tags:com\.[\s\S]*?(?=\n========================\s*\n|$)/);
  const sectionText = sectionMatch ? sectionMatch[0] : text;

  const results = [];
  const indexRe = /Index-(\d+),[\s\S]*?(?=\n\s*Index-\d+,|\n\s*$|$)/g;
  let match;
  while ((match = indexRe.exec(sectionText)) !== null) {
    const index = parseInt(match[1], 10);
    const block = match[0];
    const metrics = parseIndexBlock(block);
    results.push({ index, ...metrics });
  }

  results.sort((a, b) => a.index - b.index);
  return results;
}

/**
 * 从 pathPrefix 段落中提取 Index 块。
 * 策略：直接定位 "引用链前缀匹配" 关键字，然后按 Index 编号单调递增
 *       来界定段落范围——一旦编号回退（如从 5 回到 1），说明已进入下一个段落。
 *       不依赖 = 分隔符或 "Total Matched" 行，稳定性更高。
 */
function extractPathPrefixChains(text) {
  const keyword = '引用链前缀匹配';
  const keywordIdx = text.indexOf(keyword);
  if (keywordIdx === -1) return [];

  // 跳过段落头行（从关键字所在行的下一个 \n 开始）
  const headerEnd = text.indexOf('\n', keywordIdx);
  if (headerEnd === -1) return [];
  const sectionText = text.slice(headerEnd + 1);

  const results = [];
  let prevIndex = 0;
  const indexRe = /Index-(\d+),[\s\S]*?(?=\n\s*Index-\d+,|$)/g;
  let match;
  while ((match = indexRe.exec(sectionText)) !== null) {
    const index = parseInt(match[1], 10);
    // Index 编号回退 → 已进入下一段落，停止收集
    if (index <= prevIndex && results.length > 0) break;
    const block = match[0];
    if (!/ShortestPath:/.test(block)) break;
    const metrics = parseIndexBlock(block);
    results.push({ index, ...metrics });
    prevIndex = index;
  }

  results.sort((a, b) => a.index - b.index);
  return results;
}

function parseNode(raw, sourceMaps = null) {
  const trimmed = raw.trim();

  // com. 开头的节点视为用户代码节点
  if (trimmed.startsWith('com.')) {
    const userMatch = trimmed.match(/^(.+\.(?:ets|ts|js))#([^(]+)\(line:\s*(\d+)\)\[.+\]$/);
    if (userMatch) {
      const rawFilePath = userMatch[1];
      const methodName = userMatch[2].trim();
      const lineNum = parseInt(userMatch[3], 10);

      let filePath = rawFilePath;
      const srcIdx = rawFilePath.indexOf('/src/');
      if (srcIdx !== -1) {
        filePath = rawFilePath.slice(srcIdx + 1);
      } else {
        const firstSlash = rawFilePath.indexOf('/');
        if (firstSlash !== -1) filePath = rawFilePath.slice(firstSlash + 1);
      }

      const node = {
        node: methodName,
        type: 'LeakObject',
        filePath,
        line: lineNum
      };

      if (sourceMaps) {
        node._resolved = resolveNode(node, sourceMaps);
      }

      return node;
    }
  }

  const typeMap = {
    SyntheticRoot: 'GC_Root',
    lexical_env: 'LexicalEnv',
    js_map: 'Map',
    js_array: 'Array',
    tagged_array: 'Array',
    JSObject: 'Object'
  };

  return {
    node: trimmed,
    type: typeMap[trimmed] || 'Unknown'
  };
}

function buildChain(shortestPath, sourceMaps = null) {
  if (!shortestPath) return [];
  const nodes = shortestPath
    .split(/\s*<-\s*/)
    .map(s => s.trim())
    .filter(Boolean);

  const ordered = nodes.reverse();

  return ordered.map((raw, index) => ({
    distance: index,
    ...parseNode(raw, sourceMaps)
  }));
}

function computeSuspectHolder(prefixChain, divergenceNode) {
  if (divergenceNode.type === 'LeakObject') {
    return divergenceNode;
  }

  for (let i = prefixChain.length - 2; i >= 0; i--) {
    if (prefixChain[i].type === 'LeakObject') {
      return prefixChain[i];
    }
  }

  return null;
}

function formatNode(n) {
  return n.type === 'LeakObject' ? `${n.node}@${n.filePath}:${n.line}` : n.node;
}

function extractCommonPrefix(top1Chain, allChains) {
  if (allChains.length < 2) return null;

  const otherChains = allChains.filter(c => c.index !== 1);

  let maxPrefixLen = 0;
  for (const other of otherChains) {
    let len = 0;
    for (let d = 0; d < Math.min(top1Chain.length, other.chain.length); d++) {
      if (top1Chain[d].node === other.chain[d].node) len++;
      else break;
    }
    if (len > maxPrefixLen) maxPrefixLen = len;
  }

  if (maxPrefixLen < 2) return null;

  const prefixNodes = top1Chain.slice(0, maxPrefixLen);
  const hasUserNode = prefixNodes.some(n => n.type === 'LeakObject');
  if (!hasUserNode) return null;

  const siblings = [];
  for (const other of otherChains) {
    if (other.chain.length <= maxPrefixLen) continue;
    let shares = true;
    for (let d = 0; d < maxPrefixLen; d++) {
      if (other.chain[d].node !== top1Chain[d].node) { shares = false; break; }
    }
    if (shares) {
      siblings.push({
        chain: other.chain,
        retainedSize: other.retainedSize
      });
    }
  }

  if (siblings.length === 0) return null;

  const divergenceNode = prefixNodes[prefixNodes.length - 1];
  const suspectHolder = computeSuspectHolder(prefixNodes, divergenceNode);

  return {
    prefixChain: prefixNodes,
    divergenceNode,
    siblingChains: siblings,
    suspectHolder
  };
}

/* ───────── 文件读取辅助 ───────── */

/**
 * 读取文件并自动检测编码（UTF-16LE BOM / UTF-8 BOM / GBK fallback）。
 */
function readFileWithEncoding(filePath) {
  const buf = fs.readFileSync(filePath);

  if (buf[0] === 0xFF && buf[1] === 0xFE) {
    return buf.slice(2).toString('utf16le');
  } else if (buf[0] === 0xEF && buf[1] === 0xBB && buf[2] === 0xBF) {
    const decoded = buf.slice(3).toString('utf-8');
    return decoded.includes('\ufffd')
      ? new TextDecoder('gbk').decode(buf.slice(3))
      : decoded;
  } else {
    const decoded = buf.toString('utf-8');
    return decoded.includes('\ufffd')
      ? new TextDecoder('gbk').decode(buf)
      : decoded;
  }
}

/**
 * 加载 sourceMap 文件，返回 sourceMaps 对象或 null。
 */
function loadSourceMap(sourceMapUrl) {
  if (!sourceMapUrl) return null;
  try {
    const mapBuf = fs.readFileSync(sourceMapUrl);
    let mapContent;
    if (mapBuf[0] === 0xFF && mapBuf[1] === 0xFE) {
      mapContent = mapBuf.slice(2).toString('utf16le');
    } else if (mapBuf[0] === 0xEF && mapBuf[1] === 0xBB && mapBuf[2] === 0xBF) {
      mapContent = mapBuf.slice(3).toString('utf-8');
    } else {
      mapContent = mapBuf.toString('utf-8');
    }
    return JSON.parse(mapContent.replace(/^\uFEFF/, ''));
  } catch (err) {
    console.error('Warning: failed to load source map:', err.message);
    return null;
  }
}

/* ───────── Step 1 ───────── */

/**
 * Step 1: 解析 tags top30 输出 → intermediate.json
 *
 * CLI: node stage1-parser.mjs --step=1 <ark-x-output.txt> <intermediate.json> <snapshotFile>
 */
function runStep1(args) {
  const [inputPath, outputPath, snapshotFile = ''] = args;

  const text = readFileWithEncoding(inputPath);

  // 1. 解析 tags 段落中的所有 Index 条目
  const allTopChains = extractAllTopChains(text);
  if (allTopChains.length === 0) {
    console.error('No reference chains found in ark-x output');
    process.exit(1);
  }

  const top1 = allTopChains[0];

  // 2. 保留 raw node names（root→leaf 顺序）
  const rawNodesLeafToRoot = top1.shortestPath.split(/\s*<-\s*/).map(s => s.trim()).filter(Boolean);
  const rawNodeNames = rawNodesLeafToRoot.slice().reverse(); // root→leaf

  // 3. 构建解析后的链（不带 sourceMap）
  const top1Chain = buildChain(top1.shortestPath, null);

  const allChainsWithParsed = allTopChains.map(entry => ({
    ...entry,
    chain: buildChain(entry.shortestPath, null)
  }));

  // 4. 计算 commonPrefix
  const commonPrefix = extractCommonPrefix(top1Chain, allChainsWithParsed);

  const intermediate = {
    rawNodeNames,
    commonPrefix,
    top1ShortestPath: top1.shortestPath,
    top1Chain,
    top1RetainedSize: top1.retainedSize,
    snapshotFile
  };

  fs.writeFileSync(outputPath, JSON.stringify(intermediate, null, 2));
  console.log('Step 1 intermediate output written to:', outputPath);
}

/* ───────── Step 2 ───────── */

/**
 * Step 2: 读取 intermediate.json + pathPrefix 输出 → stage1_output.json
 *
 * CLI: node stage1-parser.mjs --step=2 <intermediate.json> <ark-x-output-pathprefix.txt> <stage1_output.json> <projectPath> <snapshotFile> <sourceMapUrl>
 */
function runStep2(args) {
  const [intermediatePath, pathPrefixInputPath, outputPath, projectPath = '', snapshotFile = '', sourceMapUrl = ''] = args;

  // 1. 读取 intermediate.json
  const intermediate = JSON.parse(fs.readFileSync(intermediatePath, 'utf-8'));
  const commonPrefix = intermediate.commonPrefix || null;

  // 2. 读取 pathPrefix 输出文件
  const text = readFileWithEncoding(pathPrefixInputPath);

  // 3. 加载 sourceMap
  const sourceMaps = loadSourceMap(sourceMapUrl);

  // 4. 解析 pathPrefix 段落中的 Index 条目
  const pathPrefixChains = extractPathPrefixChains(text);
  if (pathPrefixChains.length === 0) {
    console.error('No reference chains found in pathPrefix output');
    process.exit(1);
  }

  // 5. 选择 retainedSize 最大的链（pathPrefix 结果已保证每条链至少包含一个用户代码节点）
  let bestEntry = null;
  let bestChain = null;
  for (const entry of pathPrefixChains) {
    if (!bestEntry || entry.retainedSize > bestEntry.retainedSize) {
      bestEntry = entry;
      bestChain = buildChain(entry.shortestPath, null);
    }
  }

  if (!bestEntry) {
    console.error('No valid reference chain found in pathPrefix output (all shortestPath are empty)');
    process.exit(1);
  }

  // 6. 如果 top1 不是最终选中的链，把 top1 加入 siblingChains
  if (commonPrefix && commonPrefix.siblingChains) {
    const top1Chain = intermediate.top1Chain;
    // 比较两个链的节点名称是否相同
    const chainsEqualByNodeName = (a, b) => {
      if (!a || !b || a.length !== b.length) return false;
      for (let i = 0; i < a.length; i++) {
        if (a[i].node !== b[i].node) return false;
      }
      return true;
    };
    if (top1Chain && !chainsEqualByNodeName(top1Chain, bestChain)) {
      commonPrefix.siblingChains.push({
        chain: top1Chain,
        retainedSize: intermediate.top1RetainedSize || 0
      });
    }
  }

  // 7. 对选中的链应用 sourceMap 反混淆（复用 bestChain，仅补 sourceMap）
  for (const node of bestChain) {
    if (node.type === 'LeakObject' && node.filePath && typeof node.line === 'number') {
      node._resolved = resolveNode(node, sourceMaps);
    }
  }
  const finalChain = bestChain;

  // 8. 构建 leakObject
  const leafNode = finalChain[finalChain.length - 1];
  const leakNode = finalChain.findLast(n => n.type === 'LeakObject');

  const finalLeakObject = {
    className: leafNode ? (leafNode.node || '') : '',
    filePath: leafNode ? (leafNode.filePath || '') : '',
    line: leafNode ? (leafNode.line || 0) : 0,
    retainedSize: bestEntry.retainedSize,
    retainedSizePercent: bestEntry.retainedSizePercent,
    shallowSize: bestEntry.shallowSize,
    instanceCount: bestEntry.count
  };

  // 8. 计算 stack_key
  const finalStackKey = leakNode
    ? `${leakNode.node}@${leakNode.filePath}:${leakNode.line}`
    : (leafNode ? leafNode.node : '');

  // 9. 对 commonPrefix 中的节点应用 sourceMap 反混淆
  if (commonPrefix && sourceMaps) {
    if (commonPrefix.prefixChain) {
      for (const node of commonPrefix.prefixChain) {
        if (node.type === 'LeakObject' && node.filePath && typeof node.line === 'number') {
          node._resolved = resolveNode(node, sourceMaps);
        }
      }
    }
    if (commonPrefix.divergenceNode && commonPrefix.divergenceNode.type === 'LeakObject'
        && commonPrefix.divergenceNode.filePath && typeof commonPrefix.divergenceNode.line === 'number') {
      commonPrefix.divergenceNode._resolved = resolveNode(commonPrefix.divergenceNode, sourceMaps);
    }
    if (commonPrefix.suspectHolder && commonPrefix.suspectHolder.type === 'LeakObject'
        && commonPrefix.suspectHolder.filePath && typeof commonPrefix.suspectHolder.line === 'number') {
      commonPrefix.suspectHolder._resolved = resolveNode(commonPrefix.suspectHolder, sourceMaps);
    }
  }

  // 9b. 对 siblingChains 中的节点应用 sourceMap 反解并生成 shortestPath 字符串
  let anySiblingResolved = false;
  if (commonPrefix && commonPrefix.siblingChains) {
    for (const sib of commonPrefix.siblingChains) {
      if (sib.chain) {
        if (sourceMaps) {
          for (const node of sib.chain) {
            if (node.type === 'LeakObject' && node.filePath && typeof node.line === 'number') {
              if (resolveNode(node, sourceMaps)) anySiblingResolved = true;
            }
          }
        }
        sib.shortestPath = sib.chain.slice().reverse().map(formatNode).join(' <- ');
        delete sib.chain;
      }
    }
  }

  const deobfuscated = finalChain.some(n => n._resolved)
    || (commonPrefix?.prefixChain?.some(n => n._resolved) ?? false)
    || anySiblingResolved;

  // 清理内部临时标记
  for (const n of finalChain) delete n._resolved;
  if (commonPrefix?.prefixChain) for (const n of commonPrefix.prefixChain) delete n._resolved;
  if (commonPrefix?.divergenceNode) delete commonPrefix.divergenceNode._resolved;
  if (commonPrefix?.suspectHolder) delete commonPrefix.suspectHolder._resolved;

  // 10. 组装最终输出
  const stage1Output = {
    processedChains: [
      {
        chainId: 'chain-001',
        leakObject: finalLeakObject,
        chain: finalChain,
        snapshotFile,
        sourceMapUrl,
        projectPath,
        deobfuscated
      }
    ],
    stack_key: finalStackKey,
    commonPrefix
  };

  fs.writeFileSync(outputPath, JSON.stringify(stage1Output, null, 2));
  console.log('Stage 1 output written to:', outputPath);
}

/* ───────── 入口 ───────── */

function main() {
  const args = process.argv.slice(2);

  if (args.length < 2 || !args[0].startsWith('--step=')) {
    console.error('Usage:');
    console.error('  node stage1-parser.mjs --step=1 <ark-x-output.txt> <intermediate.json> <snapshotFile>');
    console.error('  node stage1-parser.mjs --step=2 <intermediate.json> <ark-x-output-pathprefix.txt> <stage1_output.json> <projectPath> <snapshotFile> <sourceMapUrl>');
    process.exit(1);
  }

  const stepArg = args[0].split('=')[1];
  const restArgs = args.slice(1);

  if (stepArg === '1') {
    if (restArgs.length < 2) {
      console.error('Step 1 requires: <ark-x-output.txt> <intermediate.json> [<snapshotFile>]');
      process.exit(1);
    }
    runStep1(restArgs);
  } else if (stepArg === '2') {
    if (restArgs.length < 3) {
      console.error('Step 2 requires: <intermediate.json> <ark-x-output-pathprefix.txt> <stage1_output.json> [<projectPath>] [<snapshotFile>] [<sourceMapUrl>]');
      process.exit(1);
    }
    runStep2(restArgs);
  } else {
    console.error(`Unknown step: ${stepArg}. Use --step=1 or --step=2.`);
    process.exit(1);
  }
}

main();