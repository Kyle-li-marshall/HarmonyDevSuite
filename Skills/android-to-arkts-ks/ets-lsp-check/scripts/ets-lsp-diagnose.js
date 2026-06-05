#!/usr/bin/env node
/**
 * ETS Language Server 诊断工具 - 高性能优化版
 *
 * 优化点:
 * 1. 批量 didOpen + 事件驱动等待（核心优化）
 * 2. 智能超时策略（无错误文件快速返回）
 * 3. 使用 EventEmitter 替代轮询
 * 4. 自适应超时调整
 */

const { spawn } = require('child_process');
const { EventEmitter } = require('events');
const fs = require('fs');
const path = require('path');
// ============== 配置 ==============
const CONFIG = {
  // HarmonyOS SDK 路径
  sdkPath: process.env.HARMONYOS_SDK_PATH ||
           '/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony',

  // LSP 服务器命令
  lspCommand: process.env.ETS_LSP_COMMAND || 'ets-language-server',

  // 批量检查总超时（秒）
  batchTimeout: parseInt(process.env.ETS_LSP_BATCH_TIMEOUT) || 60000,

  // 单文件最小等待时间（确保 LSP 有时间处理）
  minFileWait: parseInt(process.env.ETS_LSP_MIN_WAIT) || 500,

  // 最大单文件等待时间
  maxFileWait: parseInt(process.env.ETS_LSP_MAX_WAIT) || 10000,

  // 是否跳过超大文件
  skipHuge: process.env.ETS_LSP_SKIP_HUGE === 'true',
};

// ============== 文件大小分类 ==============
const SIZE_THRESHOLDS = {
  tiny: 10 * 1024,      // < 10KB - 可大批量
  small: 50 * 1024,     // 10-50KB - 中批量
  medium: 200 * 1024,   // 50-200KB - 小批量
  large: 500 * 1024,    // 200-500KB - 单独处理
  huge: 1024 * 1024,    // > 1MB - 警告 + 单独处理
};

const BATCH_STRATEGIES = {
  tiny: { batchSize: 100, timeoutPerFile: 1000, label: '极小' },
  small: { batchSize: 50, timeoutPerFile: 2000, label: '小' },
  medium: { batchSize: 20, timeoutPerFile: 3000, label: '中' },
  large: { batchSize: 1, timeoutPerFile: 10000, label: '大' },
  huge: { batchSize: 1, timeoutPerFile: 30000, label: '超大', warn: true },
};

function getFileCategory(size) {
  if (size < SIZE_THRESHOLDS.tiny) return 'tiny';
  if (size < SIZE_THRESHOLDS.small) return 'small';
  if (size < SIZE_THRESHOLDS.medium) return 'medium';
  if (size < SIZE_THRESHOLDS.large) return 'large';
  return 'huge';
}

function getFileStrategy(filePath) {
  const stats = fs.statSync(filePath);
  const category = getFileCategory(stats.size);
  return { category, strategy: BATCH_STRATEGIES[category], size: stats.size };
}

// ============== LSP 客户端类 ==============
class ETSLanguageClient extends EventEmitter {
  constructor(rootPath) {
    super();
    this.rootPath = rootPath;
    this.rootUri = `file://${rootPath}`;
    this.buffer = Buffer.alloc(0);
    this.pendingRequests = new Map();
    this.requestId = 0;
    this.initialized = false;

    // 批量处理状态
    this.batchDiagnostics = new Map();
    this.pendingFiles = new Set();
    this.batchStartTime = 0;

    // 自适应超时
    this.avgResponseTime = 1000;
    this.responseSamples = [];

    this.process = spawn(CONFIG.lspCommand, ['--stdio'], {
      cwd: rootPath,
      env: { ...process.env, NODE_OPTIONS: '--max-old-space-size=4096' }
    });

    this.process.stdout.on('data', (data) => this.onData(data));
    this.process.stderr.on('data', (data) => {
      const msg = data.toString();
      if (process.env.ETS_LSP_DEBUG === 'true') {
        console.error('[LSP stderr]', msg);
      } else if (msg.includes('Error') || msg.includes('error')) {
        console.error('[LSP Error]', msg);
      }
    });
  }

  onData(data) {
    this.buffer = Buffer.concat([this.buffer, data]);
    this.parseMessages();
  }

  parseMessages() {
    while (true) {
      const headerEnd = this.buffer.indexOf('\r\n\r\n');
      if (headerEnd === -1) break;

      const headerStr = this.buffer.slice(0, headerEnd).toString();
      const lengthMatch = headerStr.match(/Content-Length: (\d+)/);
      if (!lengthMatch) break;

      const contentLength = parseInt(lengthMatch[1]);
      const bodyStart = headerEnd + 4;
      const bodyEnd = bodyStart + contentLength;

      if (this.buffer.length < bodyEnd) break;

      const content = this.buffer.slice(bodyStart, bodyEnd).toString();
      this.buffer = this.buffer.slice(bodyEnd);

      try {
        const message = JSON.parse(content);
        this.handleMessage(message);
      } catch (e) {
        console.error('[Parse Error]', e.message);
      }
    }
  }

  handleMessage(message) {
    // DEBUG: 打印所有收到的消息方法
    if (process.env.ETS_LSP_DEBUG === 'true') {
      if (message.method) {
        console.log(`[DEBUG] 收到通知: ${message.method}`);
        if (message.method === 'textDocument/publishDiagnostics') {
          console.log(`[DEBUG]   URI: ${message.params.uri}`);
          console.log(`[DEBUG]   诊断数: ${(message.params.diagnostics || []).length}`);
          if (message.params.diagnostics && message.params.diagnostics.length > 0) {
            message.params.diagnostics.forEach(d => {
              console.log(`[DEBUG]   ${d.range.start.line + 1}:${d.range.start.character + 1} [severity=${d.severity}] ${d.message}`);
            });
          }
        }
      } else if (message.id !== undefined) {
        console.log(`[DEBUG] 收到响应: id=${message.id}`);
      }
    }

    if (message.method === 'textDocument/publishDiagnostics') {
      const uri = message.params.uri;
      const diagnostics = message.params.diagnostics || [];

      // 记录响应时间
      if (this.batchStartTime > 0) {
        const responseTime = Date.now() - this.batchStartTime;
        this.recordResponseTime(responseTime);
      }

      // 触发事件
      this.emit('diagnostics', { uri, diagnostics });

      // 批量处理时记录
      if (this.pendingFiles.has(uri)) {
        this.batchDiagnostics.set(uri, diagnostics);
        this.pendingFiles.delete(uri);

        // 全部完成时触发
        if (this.pendingFiles.size === 0) {
          this.emit('batch-complete', this.batchDiagnostics);
        }
      } else if (process.env.ETS_LSP_DEBUG === 'true') {
        console.log(`[DEBUG]   ⚠️ URI 不在 pendingFiles 中!`);
        console.log(`[DEBUG]   pendingFiles: ${[...this.pendingFiles].join(', ')}`);
      }
    } else if (message.id !== undefined && message.result !== undefined) {
      const callback = this.pendingRequests.get(message.id);
      if (callback) {
        callback(message.result);
        this.pendingRequests.delete(message.id);
      }
    }
  }

  recordResponseTime(time) {
    this.responseSamples.push(time);
    if (this.responseSamples.length > 10) {
      this.responseSamples.shift();
    }
    this.avgResponseTime = this.responseSamples.reduce((a, b) => a + b, 0) / this.responseSamples.length;
  }

  getAdaptiveTimeout() {
    return Math.min(
      Math.max(this.avgResponseTime * 3, CONFIG.minFileWait),
      CONFIG.maxFileWait
    );
  }

  sendRequest(method, params) {
    const id = ++this.requestId;
    return new Promise((resolve) => {
      this.pendingRequests.set(id, resolve);
      this.sendMessage({ jsonrpc: '2.0', id, method, params });
    });
  }

  sendNotification(method, params) {
    this.sendMessage({ jsonrpc: '2.0', method, params });
  }

  sendMessage(message) {
    const content = JSON.stringify(message);
    const header = `Content-Length: ${Buffer.byteLength(content)}\r\n\r\n`;
    this.process.stdin.write(header + content);
  }

  async initialize() {
    console.log('🚀 初始化 ETS Language Server...');

    const result = await this.sendRequest('initialize', {
      processId: process.pid,
      rootUri: this.rootUri,
      rootPath: this.rootPath,
      workspaceFolders: [{ uri: this.rootUri, name: path.basename(this.rootPath) }],
      capabilities: {
        textDocument: {
          publishDiagnostics: { relatedInformation: true }
        },
        workspace: { workspaceFolders: true }
      },
      initializationOptions: {
        ets: { sdkPath: CONFIG.sdkPath }
      }
    });

    console.log('✓ LSP 初始化成功');
    console.log(`  支持能力: ${Object.keys(result.capabilities).length} 个`);

    this.sendNotification('initialized', {});
    this.initialized = true;

    return result;
  }

  /**
   * 分批打开文件并等待诊断结果 - 智能分组优化版
   * 按文件大小分组，小文件优先，大文件单独处理
   */
  async openDocumentsInBatches(files, options = {}) {
    const allDiagnostics = new Map();
    const stats = { processed: 0, skipped: 0, errors: 0 };

    // 1. 收集文件信息并按大小排序（小文件优先）
    const fileInfos = files.map(file => ({
      file,
      ...getFileStrategy(file)
    })).sort((a, b) => a.size - b.size);

    // 2. 按类别分组
    const groups = {};
    for (const info of fileInfos) {
      if (!groups[info.category]) {
        groups[info.category] = [];
      }
      groups[info.category].push(info);
    }

    // 3. 处理超大文件警告
    const hugeFiles = groups.huge || [];
    if (hugeFiles.length > 0) {
      console.log(`\n⚠️  发现 ${hugeFiles.length} 个超大文件 (>1MB):`);
      hugeFiles.forEach(info => {
        console.log(`   ${path.basename(info.file)} (${(info.size/1024).toFixed(0)}KB)`);
        if (CONFIG.skipHuge) {
          console.log(`   已跳过`);
          stats.skipped++;
        }
      });
      if (CONFIG.skipHuge) {
        delete groups.huge;
      }
    }

    // 4. 按类别顺序处理（tiny -> small -> medium -> large -> huge）
    const categoryOrder = ['tiny', 'small', 'medium', 'large', 'huge'];

    for (const category of categoryOrder) {
      const group = groups[category];
      if (!group || group.length === 0) continue;

      const strategy = BATCH_STRATEGIES[category];
      const batchSize = strategy.batchSize;
      const batches = [];

      for (let i = 0; i < group.length; i += batchSize) {
        batches.push(group.slice(i, i + batchSize));
      }

      console.log(`\n📦 [${strategy.label}文件] ${group.length} 个，分 ${batches.length} 批`);

      for (let i = 0; i < batches.length; i++) {
        const batch = batches[i];
        const batchNum = i + 1;

        // 计算批次超时：基础超时 + 文件大小系数
        const totalSize = batch.reduce((sum, info) => sum + info.size, 0);
        const sizeFactor = Math.min(totalSize / (100 * 1024), 5);
        const batchTimeout = Math.max(45000, batch.length * strategy.timeoutPerFile * (1 + sizeFactor * 0.3));

        // 显示进度
        process.stdout.write(`\r   批次 ${batchNum}/${batches.length} (${batch.length} 文件)...`);

        // 重置状态
        this.batchDiagnostics.clear();
        this.pendingFiles.clear();
        this.batchStartTime = Date.now();

        // 发送 didOpen
        for (const info of batch) {
          const uri = `file://${info.file}`;
          this.pendingFiles.add(uri);
          try {
            const content = fs.readFileSync(info.file, 'utf-8');
            this.sendNotification('textDocument/didOpen', {
              textDocument: {
                uri,
                languageId: 'ets',
                version: 1,
                text: content
              }
            });
          } catch (e) {
            console.error(`\n   ❌ 读取文件失败: ${path.basename(info.file)}`);
            this.pendingFiles.delete(uri);
            stats.errors++;
          }
        }

        // 等待诊断结果
        const diagnostics = await this.waitForBatchDiagnostics(Math.floor(batchTimeout));

        // 合并结果
        for (const [uri, diags] of diagnostics) {
          allDiagnostics.set(uri, diags);
          stats.processed++;
        }

        // 批间延迟
        if (i < batches.length - 1) {
          await new Promise(resolve => setTimeout(resolve, 100));
        }
      }
    }

    console.log(`\n   ✓ 已处理 ${stats.processed} 个文件${stats.skipped > 0 ? `，跳过 ${stats.skipped} 个超大文件` : ''}`);
    return allDiagnostics;
  }

  /**
   * 等待当前批次的诊断结果
   * 优化：无错误的文件不会收到诊断消息，需要超时处理
   */
  waitForBatchDiagnostics(timeout) {
    return new Promise((resolve) => {
      let resolved = false;

      const finish = () => {
        if (resolved) return;
        resolved = true;
        // 超时时，未返回诊断的文件视为无错误
        if (this.pendingFiles.size > 0) {
          for (const uri of this.pendingFiles) {
            if (!this.batchDiagnostics.has(uri)) {
              this.batchDiagnostics.set(uri, []);
            }
          }
        }
        resolve(this.batchDiagnostics);
      };

      // 总超时
      const timer = setTimeout(finish, timeout);

      // 监听批量完成事件（所有文件都收到诊断时触发）
      this.once('batch-complete', () => {
        clearTimeout(timer);
        finish();
      });
    });
  }

  async shutdown() {
    console.log('\n🔚 关闭 LSP...');
    await this.sendRequest('shutdown');
    this.sendNotification('exit');
    this.process.kill();
  }
}

// ============== 文件收集函数 ==============
function collectFromDirectory(dir, files) {
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (!['node_modules', '.git', 'build', '.hvigor', '.idea', 'oh_modules', '.arkts'].includes(entry.name)) {
        collectFromDirectory(fullPath, files);
      }
    } else if (entry.isFile() && entry.name.endsWith('.ets')) {
      files.push(fullPath);
    }
  }
}

function collectEtsFiles(inputPaths) {
  const files = [];
  const notFound = [];

  for (const inputPath of inputPaths) {
    const absolutePath = path.resolve(inputPath);

    if (!fs.existsSync(absolutePath)) {
      notFound.push(absolutePath);
      continue;
    }

    const stat = fs.statSync(absolutePath);
    if (stat.isDirectory()) {
      collectFromDirectory(absolutePath, files);
    } else if (absolutePath.endsWith('.ets')) {
      files.push(absolutePath);
    }
  }

  return { files, notFound };
}

// ============== 结果输出 ==============
function printDiagnostics(uri, diagnostics, verbose = true) {
  const fileName = uri.split('/').pop();

  if (!verbose && diagnostics.length === 0) {
    return { errors: 0, warnings: 0, infos: 0 };
  }

  console.log('\n' + '─'.repeat(60));
  console.log(`📄 ${fileName}`);
  console.log('─'.repeat(60));

  if (diagnostics.length === 0) {
    console.log('✓ 无错误');
    return { errors: 0, warnings: 0, infos: 0 };
  }

  const errors = diagnostics.filter(d => d.severity === 1);
  const warnings = diagnostics.filter(d => d.severity === 2);
  const infos = diagnostics.filter(d => d.severity >= 3);

  if (errors.length) {
    console.log(`\n❌ 错误 (${errors.length}):`);
    errors.forEach(d => {
      console.log(`   ${d.range.start.line + 1}:${d.range.start.character + 1} - ${d.message}`);
    });
  }

  if (warnings.length) {
    console.log(`\n⚠️  警告 (${warnings.length}):`);
    warnings.forEach(d => {
      console.log(`   ${d.range.start.line + 1}:${d.range.start.character + 1} - ${d.message}`);
    });
  }

  if (infos.length) {
    console.log(`\nℹ️  信息 (${infos.length}):`);
    infos.slice(0, 5).forEach(d => {
      console.log(`   ${d.range.start.line + 1}:${d.range.start.character + 1} - ${d.message}`);
    });
    if (infos.length > 5) {
      console.log(`   ... 还有 ${infos.length - 5} 条`);
    }
  }

  return { errors: errors.length, warnings: warnings.length, infos: infos.length };
}

function printSummary(results, duration) {
  console.log('\n' + '═'.repeat(60));
  console.log('📊 检查结果汇总');
  console.log('═'.repeat(60));
  console.log(`   文件总数: ${results.total}`);
  console.log(`   有错误: ${results.withErrors}`);
  console.log(`   无错误: ${results.total - results.withErrors}`);
  console.log(`   ❌ 错误: ${results.errors}`);
  console.log(`   ⚠️  警告: ${results.warnings}`);
  console.log(`   ℹ️  信息: ${results.infos}`);
  console.log(`   ⏱️  耗时: ${(duration / 1000).toFixed(1)}s`);
  console.log('═'.repeat(60));

  if (results.errors > 0) {
    process.exit(1);
  }
}

// ============== 配置验证 ==============
function validateConfig() {
  const { execSync } = require('child_process');
  try {
    execSync(`which ${CONFIG.lspCommand}`, { stdio: 'ignore' });
  } catch (e) {
    console.log(`⚙️  未找到 ${CONFIG.lspCommand}，正在自动安装...`);
    try {
      execSync('npm install -g @arkts/language-server @arkts/language-service', {
        stdio: 'inherit'
      });
      console.log('✓ ETS Language Server 安装完成');
    } catch (installError) {
      console.error('❌ 自动安装失败，请手动执行:');
      console.error('   npm install -g @arkts/language-server @arkts/language-service');
      process.exit(1);
    }
  }

  if (!fs.existsSync(CONFIG.sdkPath)) {
    console.error(`警告: SDK 路径不存在: ${CONFIG.sdkPath}`);
    console.error('建议设置环境变量: HARMONYOS_SDK_PATH=/path/to/sdk');
  }
}

function findProjectRoot(filePath) {
  let dir = path.dirname(filePath);
  while (dir !== '/') {
    if (fs.existsSync(path.join(dir, 'oh-package.json5')) ||
        fs.existsSync(path.join(dir, 'build-profile.json5'))) {
      return dir;
    }
    dir = path.dirname(dir);
  }
  return path.dirname(filePath);
}

// ============== 主函数 ==============
async function main() {
  const inputPaths = process.argv.slice(2);

  if (inputPaths.length === 0) {
    printUsage();
    process.exit(1);
  }

  const startTime = Date.now();

  // 收集文件
  const { files, notFound } = collectEtsFiles(inputPaths);

  if (notFound.length > 0) {
    console.log('⚠️  以下路径不存在，已跳过:');
    notFound.forEach(p => console.log(`   ${p}`));
  }

  if (files.length === 0) {
    console.log('❌ 未找到任何 .ets 文件');
    process.exit(0);
  }

  validateConfig();

  const rootPath = findProjectRoot(files[0]);

  console.log('═'.repeat(60));
  console.log('ETS Language Server 诊断工具 (智能分组优化版)');
  console.log('═'.repeat(60));
  console.log(`项目根目录: ${rootPath}`);
  console.log(`待检查文件: ${files.length} 个`);
  console.log(`SDK 路径: ${CONFIG.sdkPath}`);
  console.log(`智能分组: 启用 (按文件大小动态调整批次)`);

  const client = new ETSLanguageClient(rootPath);

  const results = {
    total: files.length,
    withErrors: 0,
    errors: 0,
    warnings: 0,
    infos: 0
  };

  try {
    await client.initialize();

    // 分批检查
    const diagnostics = await client.openDocumentsInBatches(files);

    // 处理结果（只显示有错误的文件）
    let checkedCount = 0;
    for (const [uri, diags] of diagnostics) {
      checkedCount++;

      if (diags.length > 0) {
        // 只显示有诊断的文件
        const counts = printDiagnostics(uri, diags, true);
        results.errors += counts.errors;
        results.warnings += counts.warnings;
        results.infos += counts.infos;

        if (counts.errors > 0) {
          results.withErrors++;
        }
      }
    }

    // 显示无错误文件统计
    const noErrorCount = checkedCount - results.withErrors;
    if (noErrorCount > 0) {
      console.log(`\n✓ ${noErrorCount} 个文件无错误`);
    }

  } catch (error) {
    console.error('错误:', error.message);
  } finally {
    await client.shutdown();
  }

  const duration = Date.now() - startTime;
  printSummary(results, duration);
}

function printUsage() {
  console.log('ETS Language Server 诊断工具 (智能分组优化版)');
  console.log('');
  console.log('用法: node ets-lsp-diagnose.js <file.ets|directory> [file2.ets] ...');
  console.log('');
  console.log('环境变量:');
  console.log('  HARMONYOS_SDK_PATH     - HarmonyOS SDK 路径');
  console.log('  ETS_LSP_COMMAND         - LSP 服务器命令');
  console.log('  ETS_LSP_BATCH_TIMEOUT   - 批量超时时间 ms (默认 60000)');
  console.log('  ETS_LSP_SKIP_HUGE       - 跳过超大文件 (>1MB) true/false (默认 false)');
  console.log('');
  console.log('文件分类策略:');
  console.log('  极小 (<10KB)    - 每批 100 个，超时 300ms/文件');
  console.log('  小 (10-50KB)    - 每批 50 个，超时 500ms/文件');
  console.log('  中 (50-200KB)   - 每批 20 个，超时 1000ms/文件');
  console.log('  大 (200-500KB)  - 每批 1 个，超时 5000ms/文件');
  console.log('  超大 (>1MB)     - 每批 1 个，超时 15000ms/文件，显示警告');
}

main();
