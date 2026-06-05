/**
 * Huawei HarmonyOS Documentation Scraper
 *
 * Scrapes HarmonyOS API / guide docs from developer.huawei.com
 * via internal JSON APIs (getCatalogTree + getDocumentById),
 * converting HTML content to Markdown and saving to a structured folder.
 *
 * Usage:
 *   node scrape.js                        ← interactive preset selection
 *   node scrape.js --preset 1             ← 代码生成所需资料 (non-interactive)
 *   node scrape.js --preset 2             ← 代码审查所需资料 (non-interactive)
 *   node scrape.js --preset 3             ← 代码静态检查规则 (non-interactive)
 *   node scrape.js --preset 4             ← 单元测试所需资料 (non-interactive)
 *   node scrape.js --direct [options]     ← single-catalog mode (legacy)
 *
 * Direct-mode options (used with --direct):
 *   --catalog <name>       Catalog name (default: harmonyos-references)
 *   --entry <slug>         Entry page slug to load (default: ability-arkts)
 *   --categories <names>   Comma-separated top-level category names to scrape
 *   --exclude-capi         Exclude C API pages (default: true)
 *   --exclude-deprecated   Exclude deprecated pages, i.e. nodes containing "废弃" (default: false)
 *   --output <dir>         Output directory (default: ./output)
 *
 * Common options:
 *   --delay <ms>           Delay between API requests (default: 200)
 *   --resume               Resume from previous progress file
 *   --browser <channel>    msedge | chrome | chromium (default: chromium)
 *   --no-fix               Skip running fix_markdown.py after scraping
 *
 * Dependencies are checked and installed automatically on first run.
 */

const { spawnSync } = require('child_process');
const fs   = require('fs');
const path = require('path');
const readline = require('readline');

// ── Preset configurations ──────────────────────────────────────────────────
const PRESETS = {
  '1': {
    label:  '代码生成所需资料',
    output: 'arkts_code_lookup_references',
    tasks: [
      {
        label:       'ArkTS 语言指南 (harmonyos-guides/learning-arkts)',
        catalog:     'harmonyos-guides',
        entry:       'learning-arkts',
        categories:  ['基础入门'],
        kitsFilter:  ['学习ArkTS语言'],
        excludeCAPI: false,
        subdir:      'learning-arkts',
        skipCategory: true,
        skipKit:      true,
        pagesFilter: ['ArkTS编程规范', 'ArkTS语言介绍','从TypeScript到ArkTS的适配指导'],
      },
      {
        label:       '应用权限列表 (harmonyos-guides/app-permissions)',
        catalog:     'harmonyos-guides',
        entry:       'app-permissions',
        categories:  ['系统'],
        kitsFilter:  ['安全'],
        excludeCAPI: false,
        skipCategory: true,
        skipKit:      true,
        flatOutput:   true,
        pagesFilter: ['应用权限列表'],
        subdir:      'app-permissions/permissions_list',
      },
      {
        label:       '申请应用权限 (harmonyos-guides/app-permissions)',
        catalog:     'harmonyos-guides',
        entry:       'app-permissions',
        categories:  ['系统'],
        kitsFilter:  ['安全'],
        excludeCAPI: false,
        skipCategory: true,
        skipKit:      true,
        flatOutput:   true,
        pagesFilter: ['申请应用权限'],
        subdir:      'app-permissions/requesting_permission',
      },
      {
        label:       '错误码信息 (harmonyos-references/arkts-arkts-errcode)',
        catalog:     'harmonyos-references',
        entry:       'arkts-arkts-errcode',
        categories:  ['应用框架'],
        kitsFilter:  ['ArkTS（方舟编程语言）','ArkUI（方舟UI框架）'],
        excludeCAPI: false,
        excludeErrCode: false,
        skipCategory: true,
        skipKit:      false,
        pagesFilter: ['错误码'],
        subdir:      'errcode',
      },
      {
        label:       'API 参考文档 (harmonyos-references)',
        catalog:     'harmonyos-references',
        entry:       'ability-arkts',
        categories:  ['应用框架', '系统', '媒体', '图形', '应用服务', 'AI'],
        kitsFilter:  null,
        excludeCAPI: true,
        excludeDeprecated: true,
        excludePaths: ['JS组件'],
        subdir:      'harmonyos_references',
      },
    ],
  },
  '2': {
    label:  '代码审查所需资料',
    output: 'arkts_code_review_references',
    tasks: [
      {
        label:       'ArkTS 语言指南 (harmonyos-guides/learning-arkts)',
        catalog:     'harmonyos-guides',
        entry:       'learning-arkts',
        categories:  ['基础入门'],
        kitsFilter:  ['学习ArkTS语言'],
        excludeCAPI: false,
        subdir:      'learning-arkts',
        skipCategory: true,
        skipKit:      true,
        pagesFilter: ['ArkTS编程规范', 'ArkTS语言介绍','从TypeScript到ArkTS的适配指导'],
      },
      {
        label:       'ArkTS 开发指南 (harmonyos-guides/arkts)',
        catalog:     'harmonyos-guides',
        entry:       'arkts',
        categories:  ['应用框架'],
        kitsFilter:  ['ArkTS（方舟编程语言）', 'ArkUI（方舟UI框架）'],
        excludeCAPI: false,
        excludePaths: ['基于NDK构建UI', '兼容JS的类Web开发范式'],
      },
    ],
  },
  '3': {
    label:  '代码静态检查规则',
    output: 'arkts_code_linter_references',
    tasks: [
      {
        label:        'Code Linter 代码检查规则 (harmonyos-guides/ide-codelinter-rule)',
        catalog:      'harmonyos-guides',
        // entry 仅用于触发 getCatalogTree API；ide-codelinter-rule 不会触发该 API，
        // 改用同一 catalog 下已知可用的入口页，文档通过 categories/kitsFilter 过滤。
        entry:        'learning-arkts',
        categories:   ['编写与调试应用'],
        kitsFilter:   ['代码编辑'],         // 二级 kit；代码检查是其三级子节点
        pagesFilter:  ['代码检查'],         // 只保留路径中含"代码检查"的页面
        excludeCAPI:  false,
        skipCategory: true,
        skipKit:      true,
        flatOutput:   false,
        pathStart:    2,              // 跳过 pg.path[1]（代码检查/），从 pg.path[2] 开始建目录
      },
    ],
  },
  '4': {
    label:  '单元测试所需资料',
    output: 'arkts_code_test_references',
    tasks: [
      {
        label:       '自动化测试框架使用指导 (harmonyos-guides/app-testing-overview)',
        catalog:     'harmonyos-guides',
        entry:       'app-testing-overview',
        categories:  ['应用测试'],
        kitsFilter:  null,
        excludeCAPI: false,
        skipCategory: true,
        skipKit:      true,
        pagesFilter: ['自动化测试框架使用指导'],
        subdir:      'app-testing',
      },
      {
        label:       '开发自测试 (harmonyos-guides/ide-app-test)',
        catalog:     'harmonyos-guides',
        entry:       'ide-app-test',
        categories:  ['编写与调试应用'],
        kitsFilter:  null,
        excludeCAPI: false,
        skipCategory: true,
        skipKit:      true,
        pagesFilter: ['开发自测试'],
        subdir:      'ide-app-test',
      },
    ],
  },
};

// ── CLI argument parsing ───────────────────────────────────────────────────
function parseArgs() {
  const args = process.argv.slice(2);
  const opts = {
    // preset / mode
    preset: null,    // '1' | '2' | null
    direct: false,   // true = legacy single-catalog mode
    // single-catalog options (used with --direct)
    catalog:     'harmonyos-references',
    entry:       'ability-arkts',
    categories:  null,
    excludeCAPI: true,
    excludeDeprecated: false,
    output:      './output',
    // common
    delay:   200,
    resume:  false,
    browser: 'chromium',
    fix:     true,
  };

  for (let i = 0; i < args.length; i++) {
    switch (args[i]) {
      case '--preset':          opts.preset = args[++i]; break;
      case '--direct':          opts.direct = true; break;
      case '--catalog':         opts.catalog = args[++i]; break;
      case '--entry':           opts.entry = args[++i]; break;
      case '--categories':      opts.categories = args[++i].split(',').map(s => s.trim()); break;
      case '--exclude-capi':    opts.excludeCAPI = args[++i] !== 'false'; break;
      case '--no-exclude-capi': opts.excludeCAPI = false; break;
      case '--exclude-deprecated':    opts.excludeDeprecated = true; break;
      case '--no-exclude-deprecated': opts.excludeDeprecated = false; break;
      case '--output':          opts.output = args[++i]; break;
      case '--delay':           opts.delay = parseInt(args[++i], 10); break;
      case '--resume':          opts.resume = true; break;
      case '--browser':         opts.browser = args[++i]; break;
      case '--no-fix':          opts.fix = false; break;
    }
  }
  return opts;
}

// ── Dependency checker ─────────────────────────────────────────────────────
function checkAndInstallDeps(skillRoot, browser) {
  // 1. playwright npm package
  const playwrightPkg = path.join(skillRoot, 'node_modules', 'playwright');
  if (!fs.existsSync(playwrightPkg)) {
    console.log('[deps] playwright not found — installing (this only happens once)…');
    const r = spawnSync('npm', ['install', 'playwright'], {
      cwd: skillRoot,
      stdio: 'inherit',
      shell: process.platform === 'win32',
    });
    if (r.status !== 0) {
      console.error('[deps] ERROR: npm install playwright failed.');
      console.error('       Please run manually:  npm install playwright');
      process.exit(1);
    }
    console.log('[deps] playwright installed.');
  }

  // 2. Browser
  if (browser === 'chromium') {
    let chromiumInstalled = false;
    try {
      const { chromium: _c } = require(path.join(skillRoot, 'node_modules', 'playwright'));
      chromiumInstalled = fs.existsSync(_c.executablePath());
    } catch (_) {}

    if (!chromiumInstalled) {
      console.log('[deps] Playwright Chromium not found — installing (one-time download)…');
      const r = spawnSync('npx', ['playwright', 'install', 'chromium'], {
        cwd: skillRoot,
        stdio: 'inherit',
        shell: process.platform === 'win32',
      });
      if (r.status !== 0) {
        console.error('[deps] ERROR: Chromium installation failed.');
        console.error('       Please run manually:  npx playwright install chromium');
        process.exit(1);
      }
      console.log('[deps] Chromium installed.');
    }
  } else {
    const candidates = {
      msedge: [
        '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
        'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
        'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
      ],
      chrome: [
        '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
        'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
      ],
    };
    const paths = candidates[browser] || [];
    const found = paths.some(p => fs.existsSync(p)) ||
      spawnSync(process.platform === 'win32' ? 'where' : 'which',
        [browser === 'msedge' ? 'msedge' : 'google-chrome'],
        { stdio: 'pipe' }).status === 0;

    if (!found) {
      console.error(`[deps] ERROR: Browser "${browser}" not found on this system.`);
      console.error('       Install it or switch to the bundled browser with --browser chromium');
      process.exit(1);
    }
  }

  // 3. python3 (for fix_markdown.py)
  const py = spawnSync('python3', ['--version'], { stdio: 'pipe' });
  if (py.error || py.status !== 0) {
    console.warn('[deps] Warning: python3 not found — Markdown auto-fix will be skipped.');
    console.warn('       Install Python 3.8+ to enable automatic post-processing.');
  } else {
    const ver = (py.stdout || py.stderr || '').toString().trim();
    console.log(`[deps] ${ver} ✓`);
  }
}

// ── Interactive preset selection ───────────────────────────────────────────
function promptPresetSelection() {
  return new Promise((resolve) => {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });

    console.log('\n请选择需要抓取的资料方向:\n');
    console.log('  [1] 代码生成所需资料');
    console.log('      · API 参考文档 (应用框架 / 系统 / 媒体 / 图形 / 应用服务 / AI)');
    console.log('      · ArkTS 语言指南 (ArkTS语言介绍 + ArkTS编程规范)');
    console.log('      · 应用权限列表 → app-permissions/permissions_list/');
    console.log('      · 错误码信息 (ArkTS方舟编程语言) → errcode/');
    console.log('      · 申请应用权限 → app-permissions/requesting_permission/');
    console.log('      → 输出至: arkts_code_lookup_references/\n');
    console.log('  [2] 代码审查所需资料');
    console.log('      · ArkTS 语言指南 (ArkTS语言介绍 + ArkTS编程规范)');
    console.log('      · ArkTS 开发指南 (ArkTS方舟编程语言 + ArkUI方舟UI框架)');
    console.log('      → 输出至: arkts_code_review_references/\n');
    console.log('  [3] 代码静态检查规则');
    console.log('      · Code Linter 代码检查规则 (harmonyos-guides/ide-codelinter-rule)');
    console.log('      → 输出至: arkts_code_linter_references/\n');
    console.log('  [4] 单元测试所需资料');
    console.log('      · 自动化测试框架使用指导 (单元测试/UI测试/白盒性能测试)');
    console.log('      · 开发自测试 (代码自测/测试用例编写)');
    console.log('      → 输出至: arkts_code_test_references/\n');

    rl.question('请输入选项 (1、2、3 或 4): ', (answer) => {
      rl.close();
      const choice = answer.trim();
      if (choice === '1' || choice === '2' || choice === '3' || choice === '4') {
        resolve(choice);
      } else {
        console.error('\n无效输入，请输入 1、2、3 或 4');
        process.exit(1);
      }
    });
  });
}

// ── HTML to Markdown converter ─────────────────────────────────────────────
function htmlToMarkdown(html) {
  if (!html) return '';
  let md = html;

  // Remove script/style
  md = md.replace(/<script[^>]*>[\s\S]*?<\/script>/gi, '');
  md = md.replace(/<style[^>]*>[\s\S]*?<\/style>/gi, '');

  // Headings
  for (let i = 1; i <= 6; i++) {
    const hashes = '#'.repeat(i);
    md = md.replace(new RegExp(`<h${i}[^>]*>([\\s\\S]*?)<\\/h${i}>`, 'gi'), `\n${hashes} $1\n\n`);
  }

  // Code blocks
  md = md.replace(/<pre[^>]*>\s*<code[^>]*>([\s\S]*?)<\/code>\s*<\/pre>/gi, '\n```\n$1\n```\n\n');
  md = md.replace(/<pre[^>]*>([\s\S]*?)<\/pre>/gi, '\n```\n$1\n```\n\n');
  md = md.replace(/<code[^>]*>([\s\S]*?)<\/code>/gi, '`$1`');

  // Inline formatting
  md = md.replace(/<(?:strong|b)[^>]*>([\s\S]*?)<\/(?:strong|b)>/gi, '**$1**');
  md = md.replace(/<(?:em|i)[^>]*>([\s\S]*?)<\/(?:em|i)>/gi, '*$1*');

  // Links and images
  md = md.replace(/<a[^>]*href="([^"]*)"[^>]*>([\s\S]*?)<\/a>/gi, '[$2]($1)');
  md = md.replace(/<img[^>]*src="([^"]*)"[^>]*alt="([^"]*)"[^>]*\/?>/gi, '![$2]($1)');
  md = md.replace(/<img[^>]*src="([^"]*)"[^>]*\/?>/gi, '![]($1)');

  // Tables
  md = md.replace(/<table[^>]*>([\s\S]*?)<\/table>/gi, (_, content) => {
    const rows = [];
    const rowMatches = content.match(/<tr[^>]*>([\s\S]*?)<\/tr>/gi) || [];
    for (let i = 0; i < rowMatches.length; i++) {
      const cells = [];
      const cellMatches = rowMatches[i].match(/<(?:td|th)[^>]*>([\s\S]*?)<\/(?:td|th)>/gi) || [];
      for (const cell of cellMatches) {
        const text = cell.replace(/<(?:td|th)[^>]*>([\s\S]*?)<\/(?:td|th)>/gi, '$1')
          .replace(/<[^>]+>/g, '').replace(/\n/g, ' ').trim();
        cells.push(text);
      }
      rows.push(`| ${cells.join(' | ')} |`);
      if (i === 0) rows.push(`| ${cells.map(() => '---').join(' | ')} |`);
    }
    return '\n' + rows.join('\n') + '\n\n';
  });

  // Lists
  md = md.replace(/<li[^>]*>([\s\S]*?)<\/li>/gi, '- $1\n');
  md = md.replace(/<\/?(?:ul|ol)[^>]*>/gi, '\n');

  // Block elements
  md = md.replace(/<p[^>]*>([\s\S]*?)<\/p>/gi, '\n$1\n\n');
  md = md.replace(/<br\s*\/?>/gi, '\n');
  md = md.replace(/<blockquote[^>]*>([\s\S]*?)<\/blockquote>/gi, '\n> $1\n\n');
  md = md.replace(/<hr[^>]*\/?>/gi, '\n---\n\n');

  // Strip remaining tags
  md = md.replace(/<[^>]+>/g, '');

  // Decode HTML entities
  md = md.replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&nbsp;/g, ' ')
    .replace(/&#(\d+);/g, (_, code) => String.fromCharCode(parseInt(code)));

  // Clean up whitespace
  md = md.replace(/\n{4,}/g, '\n\n\n').trim();
  return md;
}

// ── Helpers ────────────────────────────────────────────────────────────────
function safeFilename(name) {
  return name.replace(/[\\/:*?"<>|]/g, '_').replace(/\s+/g, ' ').trim().substring(0, 80);
}

/**
 * Recursively collect leaf pages from a catalog tree node.
 * @param {object} node
 * @param {string[]} parentPath
 * @param {boolean} excludeCAPI
 * @param {string}  catalog          - used to build the correct source URL
 * @param {boolean} excludeDeprecated - skip nodes whose name contains "废弃"
 * @param {boolean} excludeErrCode    - skip nodes whose name contains "错误码" (default: true)
 */
function collectPages(node, parentPath = [], excludeCAPI = true, catalog = 'harmonyos-references', excludeDeprecated = false, excludeErrCode = true) {
  const pages = [];
  const name = node.nodeName;
  const currentPath = [...parentPath, name];

  if (excludeCAPI && /^C\s*API/i.test(name)) return pages;
  if (excludeErrCode && /错误码/.test(name)) return pages;
  if (/已停止维护/.test(name)) return pages;
  if (excludeDeprecated && /废弃/.test(name)) return pages;

  if (node.isLeaf && node.relateDocument) {
    pages.push({
      title: name,
      slug:  node.relateDocument,
      docId: node.relateDocId || '',
      path:  currentPath,
      url:   `https://developer.huawei.com/consumer/cn/doc/${catalog}/${node.relateDocument}`,
    });
  }

  if (node.children) {
    for (const child of node.children) {
      pages.push(...collectPages(child, currentPath, excludeCAPI, catalog, excludeDeprecated, excludeErrCode));
    }
  }
  return pages;
}

// ── Main ───────────────────────────────────────────────────────────────────
async function main() {
  const opts = parseArgs();

  // ── Step 0: Ensure all dependencies are available ──────────────────────
  const SKILL_ROOT = path.resolve(__dirname, '..');
  checkAndInstallDeps(SKILL_ROOT, opts.browser);
  const { chromium } = require('playwright');

  // ── Step 0.5: Resolve tasks (preset / interactive / direct) ────────────
  let tasks, BASE;

  if (opts.direct) {
    // Legacy single-catalog mode
    tasks = [{
      label:       `${opts.catalog}/${opts.entry}`,
      catalog:     opts.catalog,
      entry:       opts.entry,
      categories:  opts.categories,
      kitsFilter:  null,
      excludeCAPI: opts.excludeCAPI,
      excludeDeprecated: opts.excludeDeprecated,
    }];
    BASE = path.resolve(opts.output);
  } else {
    // Preset mode: use --preset flag or ask interactively
    let presetKey = opts.preset;
    if (!presetKey) presetKey = await promptPresetSelection();

    const preset = PRESETS[presetKey];
    if (!preset) {
      console.error(`Unknown preset: "${presetKey}". Valid values: 1, 2, 3, 4`);
      process.exit(1);
    }
    console.log(`\n✓ 已选择: ${preset.label}`);
    tasks = preset.tasks;
    // --output overrides the preset default
    BASE = path.resolve(opts.output !== './output' ? opts.output : preset.output);
  }

  // ── Progress ────────────────────────────────────────────────────────────
  const PROGRESS_FILE = path.join(BASE, '.scrape_progress.json');
  let progress = { completed: {} };
  if (opts.resume && fs.existsSync(PROGRESS_FILE)) {
    progress = JSON.parse(fs.readFileSync(PROGRESS_FILE, 'utf-8'));
    console.log(`Resuming: ${Object.keys(progress.completed).length} pages already done.`);
  }

  // ── Launch browser (shared across all tasks) ────────────────────────────
  const launchOpts = { headless: true };
  if (opts.browser && opts.browser !== 'chromium') launchOpts.channel = opts.browser;
  const browser = await chromium.launch(launchOpts);
  const context = await browser.newContext({
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
  });
  let totalSuccess = 0, totalFail = 0, totalSkipped = 0, totalPages = 0;

  // ── Step 1–3: Process each task ─────────────────────────────────────────
  for (let ti = 0; ti < tasks.length; ti++) {
    const task = tasks[ti];
    const page = await context.newPage();
    try {
    console.log(`\n${'═'.repeat(60)}`);
    console.log(`任务 ${ti + 1}/${tasks.length}: ${task.label}`);
    console.log(`${'═'.repeat(60)}`);

    // ── Capture catalog tree for this task ────────────────────────────────
    let catalogTree = null;
    const onResponse = async (response) => {
      if (response.url().includes('getCatalogTree')) {
        try { catalogTree = await response.json(); } catch (_) {}
      }
    };
    page.on('response', onResponse);
    catalogTree = null; // reset before navigation

    console.log(`Loading page: ${task.catalog}/${task.entry}`);
    const entryUrl = `https://developer.huawei.com/consumer/cn/doc/${task.catalog}/${task.entry}`;
    try {
      await page.goto(entryUrl, { waitUntil: 'commit', timeout: 30000 });
    } catch (_) {}

    for (let i = 0; i < 30 && !catalogTree; i++) {
      await page.waitForTimeout(2000);
      if (i % 5 === 4) console.log(`  Waiting for catalog tree… ${(i + 1) * 2}s`);
    }
    page.off('response', onResponse);

    if (!catalogTree?.value) {
      console.error(`ERROR: Failed to capture catalog tree for "${task.catalog}" — skipping task.`);
      continue;
    }

    const tree = catalogTree.value.catalogTreeList;
    console.log('Top-level categories:');
    tree.forEach(n => console.log(`  - ${n.nodeName} (${n.children?.length || 0} children)`));

    // ── Filter to target categories ───────────────────────────────────────
    const targetCategories = task.categories
      ? tree.filter(n => task.categories.includes(n.nodeName))
      : tree;

    if (targetCategories.length === 0) {
      console.error(`No matching categories found for: ${task.categories?.join(', ')} — skipping task.`);
      continue;
    }

    // ── Build category → kit → pages mapping ─────────────────────────────
    const allKitPages = {};
    for (const cat of targetCategories) {
      const categoryName = cat.nodeName;
      console.log(`\n  [${categoryName}]`);
      if (!allKitPages[categoryName]) allKitPages[categoryName] = {};

      for (const kit of (cat.children || [])) {
        const kitName = kit.nodeName;

        // Apply kitsFilter (optional second-level filter)
        if (task.kitsFilter && !task.kitsFilter.includes(kitName)) {
          console.log(`    SKIP ${kitName} (not in kitsFilter)`);
          continue;
        }

        const excludeErrCode = task.excludeErrCode !== undefined ? task.excludeErrCode : true;
        const pages = collectPages(kit, [], task.excludeCAPI, task.catalog, task.excludeDeprecated || false, excludeErrCode);
        // Apply pagesFilter: keep only pages whose path contains a matching term
        const filteredPages = task.pagesFilter
          ? pages.filter(pg => task.pagesFilter.some(term => pg.path.some(p => p.includes(term))))
          : pages;
        // Apply excludePaths: remove pages whose path contains any excluded term
        const finalPages = task.excludePaths
          ? filteredPages.filter(pg => !task.excludePaths.some(term => pg.path.some(p => p.includes(term))))
          : filteredPages;
        if (finalPages.length === 0) {
          console.log(`    SKIP ${kitName}: 0 pages`);
          continue;
        }
        allKitPages[categoryName][kitName] = { pages: finalPages };
        console.log(`    ${kitName}: ${finalPages.length} pages`);
      }
    }

    // ── Create output directories ─────────────────────────────────────────
    const TASK_BASE = task.subdir ? path.join(BASE, task.subdir) : BASE;
    if (!fs.existsSync(TASK_BASE)) fs.mkdirSync(TASK_BASE, { recursive: true });
    if (!task.skipCategory) {
      for (const categoryName of Object.keys(allKitPages)) {
        fs.mkdirSync(path.join(TASK_BASE, safeFilename(categoryName)), { recursive: true });
      }
    }

    let taskTotal = 0;
    for (const kits of Object.values(allKitPages)) {
      for (const { pages } of Object.values(kits)) taskTotal += pages.length;
    }
    totalPages += taskTotal;
    console.log(`\nPages in this task: ${taskTotal}`);

    // ── Fetch all documents ───────────────────────────────────────────────
    for (const [categoryName, kits] of Object.entries(allKitPages)) {
      const categoryDir = task.skipCategory ? TASK_BASE : path.join(TASK_BASE, safeFilename(categoryName));

      for (const [kitName, { pages }] of Object.entries(kits)) {
        const kitDir = task.skipKit ? categoryDir : path.join(categoryDir, safeFilename(kitName));
        if (!fs.existsSync(kitDir)) fs.mkdirSync(kitDir, { recursive: true });

        console.log(`\n=== ${categoryName}/${kitName} (${pages.length} pages) ===`);

        // Deduplicate filenames within this kit
        const nameCount = {};
        for (const pg of pages) {
          const baseName = safeFilename(pg.title);
          nameCount[baseName] = (nameCount[baseName] || 0) + 1;
        }

        for (let i = 0; i < pages.length; i++) {
          const pg = pages[i];

          // Honour subdirectory structure from page path (unless flatOutput is set)
          let currentDir = kitDir;
          if (!task.flatOutput && pg.path.length > 2) {
            const pathStart = task.pathStart !== undefined ? task.pathStart : 1;
            for (let j = pathStart; j < pg.path.length - 1; j++) {
              currentDir = path.join(currentDir, safeFilename(pg.path[j]));
              if (!fs.existsSync(currentDir)) fs.mkdirSync(currentDir, { recursive: true });
            }
          }

          const baseName = safeFilename(pg.title);
          const fileName = nameCount[baseName] > 1
            ? `${baseName} (${pg.slug.replace(/[\\/:*?"<>|]/g, '_').substring(0, 40)}).md`
            : `${baseName}.md`;
          const filePath = path.join(currentDir, fileName);

          if (progress.completed[pg.slug] || fs.existsSync(filePath)) {
            totalSkipped++;
            continue;
          }

          process.stdout.write(`  [${i + 1}/${pages.length}] ${pg.title}... `);

          const result = await page.evaluate(async ({ slug, catalogName }) => {
            try {
              const resp = await fetch(
                'https://svc-drcn.developer.huawei.com/community/servlet/consumer/cn/documentPortal/getDocumentById',
                {
                  method:  'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body:    JSON.stringify({ objectId: slug, version: '', catalogName, language: 'cn' }),
                }
              );
              const data = await resp.json();
              if (data.code === 0 && data.value) {
                return { title: data.value.title || '', content: data.value.content?.content || '', success: true };
              }
              return { error: `API ${data.code}: ${data.message || ''}`, success: false };
            } catch (e) {
              return { error: e.message, success: false };
            }
          }, { slug: pg.slug, catalogName: task.catalog });

          if (result.success && result.content) {
            const markdown = htmlToMarkdown(result.content);
            fs.writeFileSync(filePath, `# ${result.title || pg.title}\n\n> 来源: ${pg.url}\n\n${markdown}`, 'utf-8');
            progress.completed[pg.slug] = true;
            totalSuccess++;
            console.log(`OK (${markdown.length} chars)`);
          } else {
            totalFail++;
            console.log(`FAIL: ${result.error}`);
          }

          if ((totalSuccess + totalFail) % 50 === 0) {
            fs.writeFileSync(PROGRESS_FILE, JSON.stringify(progress));
          }

          await page.waitForTimeout(opts.delay);
        }
      }
    }

    // Save progress after each task completes
    fs.writeFileSync(PROGRESS_FILE, JSON.stringify(progress));
    console.log(`\n任务 ${ti + 1} 完成.`);
    } finally {
      await page.close();
    }
  }

  await browser.close();

  // ── Step 4: Fix Markdown syntax errors ────────────────────────────────
  if (opts.fix) {
    const fixScript = path.join(__dirname, 'fix_markdown.py');
    if (fs.existsSync(fixScript)) {
      console.log('\n========== FIXING MARKDOWN ==========');
      const result = spawnSync('python3', [fixScript, BASE], { stdio: 'inherit' });
      if (result.error) {
        console.warn(`Warning: could not launch python3 — ${result.error.message}`);
        console.warn('Run manually: python3 scripts/fix_markdown.py <output-dir>');
      } else if (result.status !== 0) {
        console.warn(`Warning: fix_markdown.py exited with code ${result.status}`);
      }
    } else {
      console.warn('Warning: scripts/fix_markdown.py not found, skipping Markdown fixes.');
    }
  }

  console.log(`\n${'═'.repeat(40)}`);
  console.log('DONE');
  console.log(`${'═'.repeat(40)}`);
  console.log(`Success:  ${totalSuccess}`);
  console.log(`Failed:   ${totalFail}`);
  console.log(`Skipped:  ${totalSkipped}`);
  console.log(`Total:    ${totalPages}`);
  console.log(`Output:   ${BASE}`);
}

main().catch(e => {
  console.error('Fatal error:', e.message);
  process.exit(1);
});
