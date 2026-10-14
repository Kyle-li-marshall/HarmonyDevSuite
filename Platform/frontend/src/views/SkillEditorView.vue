<script setup lang="ts">
import { ref, onMounted, watch, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { getSkills, getSkillFiles, readSkillFile, writeSkillFile, downloadSkill, updateSkillMeta, pullSkillStream } from '../api'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import { Refresh, Download, Edit, View, Search, Link, Close } from '@element-plus/icons-vue'
import { isTrustedExternalSkillSource } from '../features/skills/trustedSources'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/core'
import bashLang from 'highlight.js/lib/languages/bash'
import cssLang from 'highlight.js/lib/languages/css'
import javascriptLang from 'highlight.js/lib/languages/javascript'
import jsonLang from 'highlight.js/lib/languages/json'
import markdownLang from 'highlight.js/lib/languages/markdown'
import pythonLang from 'highlight.js/lib/languages/python'
import typescriptLang from 'highlight.js/lib/languages/typescript'
import xmlLang from 'highlight.js/lib/languages/xml'
import yamlLang from 'highlight.js/lib/languages/yaml'
import 'highlight.js/styles/github.css'

const { t } = useI18n()

interface SkillFile {
  path: string
  name: string
  size: number
  is_editable: boolean
}

interface Skill {
  name: string
  description: string
  source?: string
  has_skill_md: boolean
  has_workflow: boolean
  has_roles: boolean
}

interface Category {
  name: string
  skills: Skill[]
  skill_count: number
}

type SkillSource = 'local' | 'modelscope' | 'matrix'

interface ModelScopeSkill {
  id: string
  display_name: string
  description: string
  developer?: string
  source_url?: string
  category?: string
  tags?: string[]
  logo_url?: string
  view_count?: number
  downloads?: number
  last_modified?: string
  license?: string
  locales?: {
    zh?: {
      description?: string
      category?: string
    }
  }
}

interface MatrixSkill {
  id: string
  name: string
  enName?: string
  description?: string
  repository?: string
  sourceUrl?: string
  version?: string
  latestVersion?: string
  download?: number
  view?: number
  updateTime?: string
  overallScore?: string
  securityScore?: string
  owner?: {
    enName?: string
    cnName?: string
    image?: string
  }
  organization?: {
    name?: string
    enName?: string
    image?: string
    link?: string
  }
  categoryList?: Array<{
    cnName?: string
    enName?: string
  }>
  tags?: Array<{
    name?: string
    enName?: string
  }>
}

const categories = ref<Record<string, Category>>({})
const categoryLoading = ref(true)
const externalLoading = ref(false)
const externalLoadFailed = ref(false)
const externalSyncProgress = ref('')
const lastExternalSyncAt = ref('')
const externalTotals = ref({ matrix: 0, modelscope: 0 })
const MATRIX_PAGE_SIZE = 100
const MATRIX_CONCURRENCY = 6
const MODELSCOPE_PAGE_SIZE = 50
const MODELSCOPE_HARMONY_QUERIES = ['HarmonyOS', 'OpenHarmony', 'ArkTS', 'ArkUI', 'HMOS', '鸿蒙']
const activeCategory = ref<string>('')
const activeSkill = ref<string>('')
const files = ref<SkillFile[]>([])
const activeFile = ref<string>('')
const fileContent = ref<string>('')
const saving = ref(false)
const loading = ref(false)
const modified = ref(false)
const searchText = ref('')
const editorMode = ref<'preview' | 'edit'>('preview')
const activeTab = ref('market')

hljs.registerLanguage('bash', bashLang)
hljs.registerLanguage('css', cssLang)
hljs.registerLanguage('javascript', javascriptLang)
hljs.registerLanguage('json', jsonLang)
hljs.registerLanguage('markdown', markdownLang)
hljs.registerLanguage('python', pythonLang)
hljs.registerLanguage('typescript', typescriptLang)
hljs.registerLanguage('xml', xmlLang)
hljs.registerLanguage('yaml', yamlLang)

const markdownRenderer = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: false,
  typographer: false,
  highlight(code, lang) {
    const language = lang && hljs.getLanguage(lang) ? lang : ''
    const highlighted = language
      ? hljs.highlight(code, { language }).value
      : hljs.highlightAuto(code).value
    return `<pre class="hljs"><code>${highlighted}</code></pre>`
  },
})

const fileExtension = computed(() => activeFile.value.split('.').pop()?.toLowerCase() || '')
const isMarkdownFile = computed(() => fileExtension.value === 'md')

const languageByExtension: Record<string, string> = {
  py: 'python',
  js: 'javascript',
  ts: 'typescript',
  json: 'json',
  yaml: 'yaml',
  yml: 'yaml',
  sh: 'bash',
  bat: 'bash',
  ps1: 'bash',
  css: 'css',
  html: 'xml',
  xml: 'xml',
  md: 'markdown',
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}

function renderMarkdown(source: string): string {
  const frontmatter = source.match(/^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/)
  if (!frontmatter) return markdownRenderer.render(source)

  const metadata = hljs.highlight(frontmatter[1], { language: 'yaml' }).value
  const body = source.slice(frontmatter[0].length)
  return `
    <section class="frontmatter-block">
      <div class="frontmatter-label">Skill metadata</div>
      <pre class="hljs"><code>${metadata}</code></pre>
    </section>
    ${markdownRenderer.render(body)}
  `
}

const renderedContent = computed(() => {
  if (!activeFile.value) return ''
  if (isMarkdownFile.value) return renderMarkdown(fileContent.value)

  const language = languageByExtension[fileExtension.value]
  if (language && hljs.getLanguage(language)) {
    const highlighted = hljs.highlight(fileContent.value, { language }).value
    return `<pre class="hljs code-preview"><code>${highlighted}</code></pre>`
  }
  return `<pre class="plain-preview"><code>${escapeHtml(fileContent.value)}</code></pre>`
})

// Predefined categories (from scenarios) — these can't be deleted
const predefinedCategories = [
  'android-source-analysis',
  'testcase-gen',
]

const categoryList = computed(() => Object.values(categories.value))

const filteredSkills = computed(() => {
  const cat = categories.value[activeCategory.value]
  if (!cat) return []
  if (!searchText.value) return cat.skills
  const q = searchText.value.toLowerCase()
  return cat.skills.filter(s =>
    s.name.toLowerCase().includes(q) ||
    s.description.toLowerCase().includes(q)
  )
})

const isPredefined = computed(() => predefinedCategories.includes(activeCategory.value))

const totalSkills = computed(() => Object.values(categories.value).reduce((sum, cat) => sum + cat.skill_count, 0))
const workflowCount = computed(() => Object.values(categories.value).flatMap(cat => cat.skills).filter(s => s.has_workflow).length)
const rolesCount = computed(() => Object.values(categories.value).flatMap(cat => cat.skills).filter(s => s.has_roles).length)

/** Set of all locally installed skill names for quick lookup. */
const localSkillNameSet = computed<Set<string>>(() => {
  const names = new Set<string>()
  for (const cat of Object.values(categories.value)) {
    for (const skill of cat.skills) {
      names.add(skill.name)
    }
  }
  return names
})

// --- ModelScope-style sidebar ---

// Big categories: 任务 / 框架 / 其他 / 组织
const bigCategoryNames = ['任务', '框架', '其他', '组织'] as const

const taskKeywords = ['analysis', 'gen', 'test', 'review', 'fix', 'transform', 'migrate', 'source', 'pipeline', 'orchestrate', 'vibe', 'history', 'dashboard', 'environment', 'custom']
const frameworkKeywords = ['harmony', 'android', 'ios', 'kotlin', 'java', 'arkts', 'react', 'vue', 'taro', 'flutter']

function classifyCategory(catName: string): string {
  const lower = catName.toLowerCase()
  if (frameworkKeywords.some(kw => lower.includes(kw))) return '框架'
  if (taskKeywords.some(kw => lower.includes(kw))) return '任务'
  return '其他'
}

const bigCategories = computed(() => {
  const groups: Record<string, { name: string; skill_count: number; subCategories: Category[] }> = {}
  for (const bn of bigCategoryNames) {
    groups[bn] = { name: bn, skill_count: 0, subCategories: [] }
  }
  for (const cat of categoryList.value) {
    const bn = classifyCategory(cat.name)
    groups[bn].subCategories.push(cat)
    groups[bn].skill_count += cat.skill_count
  }
  // 组织 = all
  groups['组织'].skill_count = totalSkills.value
  return groups
})

// --- Skill task tags: 需求分析/代码生成/代码转换/开发自验/集成测试/DFX ---
const taskTagNames = ['需求分析', '代码生成', '代码转换', '开发自验', '集成测试', 'DFX'] as const

const taskTagKeywords: Record<string, string[]> = {
  '需求分析': ['analysis', 'source', 'review', 'requirement', 'spec', 'design', 'plan', '需求'],
  '代码生成': ['gen', 'generate', 'create', 'build', 'scaffold', 'template', '代码生成'],
  '代码转换': ['transform', 'migrate', 'convert', 'translate', 'port', '转换', '迁移'],
  '开发自验': ['custom', 'develop', 'implement', 'orchestrate', 'vibe', 'history', 'dashboard', 'environment', '自验', '开发'],
  '集成测试': ['test', 'integration', 'e2e', 'pipeline', 'verify', 'validate', '集成', '测试'],
  'DFX': ['fix', 'debug', 'performance', 'security', 'quality', 'monitor', 'trace', 'dfx'],
}

interface SkillWithMeta extends Skill {
  categoryName: string
  categoryKey: string
  address?: string
  homepage?: string
  tags: string[]
  capability: string
  source: SkillSource
  sourceLabel: string
  isExternal: boolean
  externalId?: string
  developer?: string
  logoUrl?: string
  viewCount?: number
  remoteDownloads?: number
  updatedAt?: string
  license?: string
}

interface ExternalCatalogCache {
  version: number
  savedAt: string
  totals: {
    matrix: number
    modelscope: number
  }
  skills: SkillWithMeta[]
}

const EXTERNAL_CACHE_VERSION = 7
const EXTERNAL_CACHE_DB = 'harmony-suite-skill-catalog'
const EXTERNAL_CACHE_STORE = 'catalogs'
const EXTERNAL_CACHE_KEY = 'external-skills'

function openExternalCache(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(EXTERNAL_CACHE_DB, 1)
    request.onupgradeneeded = () => {
      const db = request.result
      if (!db.objectStoreNames.contains(EXTERNAL_CACHE_STORE)) {
        db.createObjectStore(EXTERNAL_CACHE_STORE)
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function readExternalCache(): Promise<ExternalCatalogCache | null> {
  try {
    const db = await openExternalCache()
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction(EXTERNAL_CACHE_STORE, 'readonly')
      const request = transaction.objectStore(EXTERNAL_CACHE_STORE).get(EXTERNAL_CACHE_KEY)
      request.onsuccess = () => {
        db.close()
        const cache = request.result as ExternalCatalogCache | undefined
        resolve(cache?.version === EXTERNAL_CACHE_VERSION ? cache : null)
      }
      request.onerror = () => {
        db.close()
        reject(request.error)
      }
    })
  } catch {
    return null
  }
}

async function writeExternalCache(cache: ExternalCatalogCache): Promise<boolean> {
  try {
    const db = await openExternalCache()
    const serializableCache = JSON.parse(JSON.stringify(cache)) as ExternalCatalogCache
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction(EXTERNAL_CACHE_STORE, 'readwrite')
      transaction.objectStore(EXTERNAL_CACHE_STORE).put(serializableCache, EXTERNAL_CACHE_KEY)
      transaction.oncomplete = () => {
        db.close()
        resolve(true)
      }
      transaction.onerror = () => {
        db.close()
        reject(transaction.error)
      }
    })
  } catch {
    return false
  }
}

const capabilityNames = [
  '全部',
  'HarmonyOS Skills',
  'DFX Skills',
  '迁移与跨平台',
  '测试与质量',
  'UI 与设计',
  '构建与发布',
  '需求与架构',
  'AI 与数据',
  '内容与办公',
  '开发工具与自动化',
  '通用工具',
] as const

interface CapabilityRule {
  name: string
  strong: RegExp[]
  weak: RegExp[]
}

const capabilityRules: CapabilityRule[] = [
  {
    name: 'DFX Skills',
    strong: [
      /\bdfx\b|crash|\banr\b|app[ -]?freeze|faultlog|fault[ -]?analysis|mem(ory)?[ -]?leak|\boom\b/i,
      /hyper[ -]?startup|(?:mem|memory)[ -]?(?:optimi[sz](?:e|ation)|profil(?:e|ing))/i,
      /diagnos|troubleshoot|root[ -]?cause|stability|reliability/i,
      /profiler|profiling|performance[ -]?(analysis|optimization)|trace[ -]?analysis|observability/i,
      /vulnerab|security[ -]?(scan|audit|analysis)/i,
      /故障|崩溃|闪退|卡死|卡顿|泄漏|根因|诊断|稳定性|性能分析|安全扫描/i,
    ],
    weak: [/debug|performance|memory|trace|monitor|security|deprecated|调试|性能|内存|监控|安全|废弃/i],
  },
  {
    name: '迁移与跨平台',
    strong: [
      /migrat|migration|convert|conversion|transformer|porting|android[ -]?to|cross[ -]?platform|kmp/i,
      /flutter|react[ -]?native|uni[ -]?app|taro|cordova/i,
      /迁移|转换|转译|跨平台/i,
    ],
    weak: [/adaptation|adapter|compatib|\bport\b|适配|兼容/i],
  },
  {
    name: '测试与质量',
    strong: [
      /\btest(s|ing)?\b|unit[ -]?test|integration[ -]?test|e2e|instrument[ -]?test/i,
      /validator|validation|verifier|verification|checker|checklist|lint|linter|code[ -]?quality|static[ -]?analysis/i,
      /code[ -]?review|testcase|coverage|benchmark|assert/i,
      /测试|验证|校验|检查|审查|质量|覆盖率|基准/i,
    ],
    weak: [/review|audit|syntax|规范|用例/i],
  },
  {
    name: '构建与发布',
    strong: [
      /\bbuild\b|compiler|compile|deploy|deployment|release|publish|packag|installer|installation/i,
      /hvigor|ohpm|signing|artifact|\bci\b|\bcd\b/i,
      /构建|编译|部署|发布|打包|安装|签名/i,
    ],
    weak: [/pipeline|environment|dependency|dependencies|流水线|环境|依赖/i],
  },
  {
    name: 'UI 与设计',
    strong: [
      /figma|ui[ /-]?ux|\bux\b|visual|frontend[ -]?design|design[ -]?system|screenshot/i,
      /layout|styling|stylesheet|\bcss\b|animation|transition|theme|accessibility/i,
      /界面|视觉|设计系统|截图|布局|样式|动画|交互|无障碍/i,
    ],
    weak: [/frontend|front[ -]?end|component|design|前端|组件|设计/i],
  },
  {
    name: '需求与架构',
    strong: [
      /requirement|\bprd\b|\bspec\b|specification|architecture|architect/i,
      /intent|feature[ -]?tree|source[ -]?(code[ -]?)?analysis|analysis[ -]?team/i,
      /knowledge[ -]?(retriever|base)|documentation|document[ -]?(generator|writer)|research/i,
      /需求|规格|架构|意图|特性树|源码分析|知识库|文档生成|调研/i,
    ],
    weak: [/planning|plan|analysis|knowledge|documentation|document|需求|规划|分析|知识|文档/i],
  },
  {
    name: 'AI 与数据',
    strong: [
      /\bai\b|artificial intelligence|\bllm\b|prompt|\brag\b|embedding|vector/i,
      /machine[ -]?learning|deep[ -]?learning|image[ -]?generation|video[ -]?generation|speech|\bnlp\b/i,
      /database|\bsql\b|data[ -]?(analysis|processing|science|pipeline)/i,
      /人工智能|大模型|提示词|向量|机器学习|深度学习|数据库|数据分析|图像生成|视频生成|语音/i,
    ],
    weak: [/agent|model|ocr|audio|智能体|模型|数据/i],
  },
  {
    name: '内容与办公',
    strong: [
      /\bpdf\b|\bpptx?\b|\bdocx?\b|\bxlsx?\b|spreadsheet|slide[ -]?deck|presentation/i,
      /copywriting|content[ -]?(writing|creation)|blog|newsletter|email[ -]?(writing|campaign)|social[ -]?media/i,
      /marketing|\bseo\b|advertising|translation|localization/i,
      /文案|写作|内容创作|演示文稿|幻灯片|表格|办公|营销|翻译|本地化/i,
    ],
    weak: [/content|writing|writer|document|内容|写作|文档/i],
  },
  {
    name: 'HarmonyOS Skills',
    strong: [
      /harmonyos|openharmony|\bhmos\b|arkts|arkui|deveco|ascf/i,
      /鸿蒙|元服务|stage[ -]?model|system[ -]?ability/i,
    ],
    weak: [/huawei|ohos|华为/i],
  },
  {
    name: '开发工具与自动化',
    strong: [
      /\bmcp\b|\bcli\b|command[ -]?line|automation|automate|workflow/i,
      /github|gitlab|\bgit\b|terminal|shell|browser|scraper|crawler|filesystem|file[ -]?system/i,
      /developer[ -]?tool|devtool|toolkit/i,
      /自动化|工作流|命令行|终端|浏览器|爬虫|开发工具/i,
    ],
    weak: [/\bsdk\b|\bapi\b|tool|工具/i],
  },
]

function matchingPatternCount(patterns: RegExp[], text: string): number {
  return patterns.reduce((count, pattern) => count + Number(pattern.test(text)), 0)
}

function classifyCapability(skillName: string, skillDesc: string, metadata: string): string {
  const name = skillName.toLowerCase()
  const description = skillDesc.toLowerCase()
  const context = metadata.toLowerCase()

  // A strong name match expresses the skill's primary purpose more reliably than prose.
  let titleWinner = ''
  let titleScore = 0
  for (const rule of capabilityRules) {
    const score = matchingPatternCount(rule.strong, name)
    if (score > titleScore) {
      titleWinner = rule.name
      titleScore = score
    }
  }
  if (titleWinner) return titleWinner

  let bestName = '通用工具'
  let bestScore = 0
  for (const rule of capabilityRules) {
    const score =
      matchingPatternCount(rule.strong, description) * 3
      + matchingPatternCount(rule.strong, context) * 2
      + matchingPatternCount(rule.weak, name) * 3
      + matchingPatternCount(rule.weak, description)
      + matchingPatternCount(rule.weak, context)
    if (score > bestScore) {
      bestName = rule.name
      bestScore = score
    }
  }
  return bestName
}

function getSkillTags(skillName: string, skillDesc: string, categoryName: string): string[] {
  const combined = `${skillName} ${skillDesc} ${categoryName}`.toLowerCase()
  const tags: string[] = []
  for (const [tag, keywords] of Object.entries(taskTagKeywords)) {
    if (keywords.some(kw => combined.includes(kw.toLowerCase()))) {
      tags.push(tag)
    }
  }
  // Default tag: 开发自验 if no match
  if (tags.length === 0) tags.push('开发自验')
  return tags
}

const SOURCE_LABELS: Record<string, string> = {
  local: '本地',
  matrix: 'Matrix',
  modelscope: 'ModelScope',
}

const allSkillsWithTags = computed<SkillWithMeta[]>(() => {
  const result: SkillWithMeta[] = []
  for (const [catKey, cat] of Object.entries(categories.value)) {
    for (const skill of cat.skills) {
      const source = (skill.source || 'local') as SkillSource
      result.push({
        ...skill,
        categoryName: cat.name,
        categoryKey: catKey,
        tags: getSkillTags(skill.name, skill.description, cat.name),
        capability: classifyCapability(skill.name, skill.description, cat.name),
        source,
        sourceLabel: SOURCE_LABELS[source] || source,
        isExternal: false,
      })
    }
  }
  return result
})

const matrixSkillSeeds: SkillWithMeta[] = [
  {
    name: 'hmos-arkui-develop-skill',
    description: '编写、审查或改进 ArkUI 代码，覆盖状态管理、组件结构、布局、动画和导航等开发场景。',
    has_skill_md: true,
    has_workflow: false,
    has_roles: false,
    categoryName: 'HarmonyOS',
    categoryKey: 'matrix:hmos-arkui-develop-skill',
    address: 'https://matrix.openharmony.cn/#/skillSquare',
    homepage: 'https://gitcode.com/openharmony-skills/hmos-arkui-develop-skill',
    tags: ['代码生成', '开发自验'],
    capability: 'HarmonyOS Skills',
    source: 'matrix',
    sourceLabel: 'Matrix',
    isExternal: true,
    developer: 'OpenHarmony',
    viewCount: 14832,
    remoteDownloads: 6077,
  },
  {
    name: 'hmos-arkts-knowledge-retriever',
    description: '检索 ArkTS 语言指南，为代码开发、审查和调试提供可追溯的语法与 API 参考。',
    has_skill_md: true,
    has_workflow: false,
    has_roles: false,
    categoryName: 'HarmonyOS',
    categoryKey: 'matrix:hmos-arkts-knowledge-retriever',
    address: 'https://matrix.openharmony.cn/#/skillSquare',
    homepage: 'https://gitcode.com/openharmony-skills/hmos-arkts-knowledge-retriever',
    tags: ['需求分析', '开发自验'],
    capability: 'HarmonyOS Skills',
    source: 'matrix',
    sourceLabel: 'Matrix',
    isExternal: true,
    developer: 'OpenHarmony',
    viewCount: 14690,
    remoteDownloads: 7105,
  },
  {
    name: 'hmos-jscrash-analysis',
    description: '分析 HarmonyOS/OpenHarmony 应用的 JS Crash 日志，定位 ArkTS/JS 层闪退根因并给出修复建议。',
    has_skill_md: true,
    has_workflow: false,
    has_roles: false,
    categoryName: 'HarmonyOS',
    categoryKey: 'matrix:hmos-jscrash-analysis',
    address: 'https://matrix.openharmony.cn/#/skillSquare',
    homepage: 'https://gitcode.com/openharmony-skills/hmos-jscrash-analysis',
    tags: ['DFX', '需求分析'],
    capability: 'DFX Skills',
    source: 'matrix',
    sourceLabel: 'Matrix',
    isExternal: true,
    developer: 'OpenHarmony',
    viewCount: 918,
    remoteDownloads: 754,
  },
  {
    name: 'hmos-cppcrash-analysis',
    description: '分析 Native 层 CppCrash 故障日志，结合信号、寄存器和调用栈定位根因。',
    has_skill_md: true,
    has_workflow: false,
    has_roles: false,
    categoryName: 'HarmonyOS',
    categoryKey: 'matrix:hmos-cppcrash-analysis',
    address: 'https://matrix.openharmony.cn/#/skillSquare',
    homepage: 'https://gitcode.com/openharmony-skills/hmos-cppcrash-analysis',
    tags: ['DFX', '需求分析'],
    capability: 'DFX Skills',
    source: 'matrix',
    sourceLabel: 'Matrix',
    isExternal: true,
    developer: 'OpenHarmony',
    viewCount: 967,
    remoteDownloads: 827,
  },
  {
    name: 'hmos-appfreeze-analysis',
    description: '自动分析 HarmonyOS Freeze 故障日志和线程堆栈，输出卡死问题的完整证据链。',
    has_skill_md: true,
    has_workflow: false,
    has_roles: false,
    categoryName: 'HarmonyOS',
    categoryKey: 'matrix:hmos-appfreeze-analysis',
    address: 'https://matrix.openharmony.cn/#/skillSquare',
    homepage: 'https://gitcode.com/openharmony-skills/hmos-appfreeze-analysis',
    tags: ['DFX', '需求分析'],
    capability: 'DFX Skills',
    source: 'matrix',
    sourceLabel: 'Matrix',
    isExternal: true,
    developer: 'OpenHarmony',
    viewCount: 810,
    remoteDownloads: 688,
  },
  {
    name: 'deveco-studio-codelinter',
    description: '运行 DevEco Studio CodeLinter，解读 HarmonyOS 静态检查结果并提供修复建议。',
    has_skill_md: true,
    has_workflow: false,
    has_roles: false,
    categoryName: 'DevEco',
    categoryKey: 'matrix:deveco-studio-codelinter',
    address: 'https://matrix.openharmony.cn/#/skillSquare',
    homepage: 'https://gitcode.com/openharmony-skills/deveco-studio-codelinter',
    tags: ['开发自验', 'DFX'],
    capability: '测试验证',
    source: 'matrix',
    sourceLabel: 'Matrix',
    isExternal: true,
    developer: 'OpenHarmony',
    viewCount: 870,
    remoteDownloads: 668,
  },
  {
    name: 'hmos-hyperstartup-adaptation',
    description: '执行 HarmonyOS HyperStartup 快启适配，覆盖风险分析、代码适配、构建验证和收益评估。',
    has_skill_md: true,
    has_workflow: false,
    has_roles: false,
    categoryName: 'HarmonyOS',
    categoryKey: 'matrix:hmos-hyperstartup-adaptation',
    address: 'https://matrix.openharmony.cn/#/skillSquare',
    homepage: 'https://gitcode.com/openharmony-skills/hmos-hyperstartup-adaptation',
    tags: ['DFX', '性能优化'],
    capability: 'DFX Skills',
    source: 'matrix',
    sourceLabel: 'Matrix',
    isExternal: true,
    developer: 'OpenHarmony',
  },
]

const externalSkills = ref<SkillWithMeta[]>([...matrixSkillSeeds])

function mergeMatrixSkills(remoteSkills: SkillWithMeta[]): SkillWithMeta[] {
  const skillsByName = new Map(
    matrixSkillSeeds.map(skill => [skill.name.toLowerCase(), skill]),
  )
  for (const skill of remoteSkills) {
    skillsByName.set(skill.name.toLowerCase(), skill)
  }
  return [...skillsByName.values()]
}

function modelScopeSkillToCatalog(skill: ModelScopeSkill): SkillWithMeta {
  const name = skill.display_name || skill.id.split('/').pop() || skill.id
  const description = skill.locales?.zh?.description || skill.description || ''
  const categoryName = skill.locales?.zh?.category || skill.category || 'ModelScope'
  const capability = classifyCapability(
    name,
    description,
    `${categoryName} ${(skill.tags || []).join(' ')}`,
  )
  const sourcePage = `https://modelscope.cn/skills/${skill.id}`
  return {
    name,
    description,
    has_skill_md: true,
    has_workflow: false,
    has_roles: false,
    categoryName,
    categoryKey: `modelscope:${skill.id}`,
    address: sourcePage,
    homepage: skill.source_url || undefined,
    tags: getSkillTags(name, description, categoryName),
    capability,
    source: 'modelscope',
    sourceLabel: 'ModelScope',
    isExternal: true,
    externalId: skill.id,
    developer: skill.developer || skill.id.split('/')[0].replace(/^@/, ''),
    logoUrl: skill.logo_url,
    viewCount: skill.view_count,
    remoteDownloads: skill.downloads,
    updatedAt: skill.last_modified,
    license: skill.license,
  }
}

function matrixSkillToCatalog(skill: MatrixSkill): SkillWithMeta {
  const name = skill.name || skill.enName || skill.id
  const description = skill.description || ''
  const categoryName = skill.organization?.name
    || skill.categoryList?.[0]?.cnName
    || skill.categoryList?.[0]?.enName
    || 'Matrix'
  const platformPage = `https://matrix.openharmony.cn/#/skillSquare/details?id=${encodeURIComponent(skill.id)}`
  const apiTags = (skill.tags || [])
    .map(tag => tag.name || tag.enName || '')
    .filter(Boolean)
  const taskTags = getSkillTags(name, description, categoryName)
  return {
    name,
    description,
    has_skill_md: true,
    has_workflow: false,
    has_roles: false,
    categoryName,
    categoryKey: `matrix:${skill.id}`,
    address: platformPage,
    homepage: skill.repository || skill.sourceUrl || undefined,
    tags: [...new Set([...apiTags, ...taskTags])].slice(0, 4),
    capability: classifyCapability(name, description, apiTags.join(' ')),
    source: 'matrix',
    sourceLabel: 'Matrix',
    isExternal: true,
    externalId: skill.id,
    developer: skill.owner?.cnName || skill.owner?.enName || skill.organization?.name,
    logoUrl: skill.organization?.image || skill.owner?.image,
    viewCount: skill.view === undefined ? undefined : Number(skill.view),
    remoteDownloads: skill.download === undefined ? undefined : Number(skill.download),
    updatedAt: skill.updateTime,
  }
}

async function fetchMatrixSkills(pageNum: number) {
  const response = await fetch('/external/matrix/registry/skill/skills', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      categoryId: '',
      keyword: '',
      orgId: '',
      pageNum,
      pageSize: MATRIX_PAGE_SIZE,
      statusList: ['2', '3', '5'],
      tagIds: [],
      scenarioIds: [],
    }),
  })
  if (!response.ok) throw new Error('Matrix request failed')
  const payload = await response.json()
  if (payload?.code !== '20000') throw new Error(payload?.message || 'Matrix request failed')
  return {
    total: Number(payload?.data?.count || 0),
    skills: (payload?.data?.list || []) as MatrixSkill[],
  }
}

async function fetchAllMatrixSkills() {
  const firstPage = await fetchMatrixSkills(1)
  const totalPages = Math.ceil(firstPage.total / MATRIX_PAGE_SIZE)
  const skills = [...firstPage.skills]
  externalTotals.value.matrix = firstPage.total
  externalSyncProgress.value = `正在同步 Matrix ${skills.length}/${firstPage.total}`

  for (let page = 2; page <= totalPages; page += MATRIX_CONCURRENCY) {
    const pageNumbers = Array.from(
      { length: Math.min(MATRIX_CONCURRENCY, totalPages - page + 1) },
      (_, index) => page + index,
    )
    const results = await Promise.all(pageNumbers.map(fetchMatrixSkills))
    for (const result of results) skills.push(...result.skills)
    externalSyncProgress.value = `正在同步 Matrix ${Math.min(skills.length, firstPage.total)}/${firstPage.total}`
  }

  const uniqueSkills = new Map(skills.map(skill => [skill.id, skill]))
  const trustedSkills = [...uniqueSkills.values()].filter(skill =>
    isTrustedExternalSkillSource({
      developer: skill.owner?.cnName || skill.owner?.enName || skill.organization?.name,
      externalId: skill.id,
      repository: skill.repository || skill.sourceUrl,
    }))
  return { total: trustedSkills.length, skills: trustedSkills }
}

async function fetchModelScopeSkills(search: string) {
  const params = new URLSearchParams({
    page_number: '1',
    page_size: String(MODELSCOPE_PAGE_SIZE),
    search,
  })
  const response = await fetch(`https://modelscope.cn/openapi/v1/skills?${params}`)
  if (!response.ok) throw new Error('ModelScope request failed')
  const payload = await response.json()
  if (payload?.success !== true) throw new Error('ModelScope request failed')
  return {
    total: Number(payload?.data?.total || 0),
    skills: (payload?.data?.skills || []) as ModelScopeSkill[],
  }
}

async function fetchHarmonyModelScopeSkills() {
  const requests = await Promise.allSettled(MODELSCOPE_HARMONY_QUERIES.map(fetchModelScopeSkills))
  const results = requests
    .filter((request): request is PromiseFulfilledResult<Awaited<ReturnType<typeof fetchModelScopeSkills>>> =>
      request.status === 'fulfilled')
    .map(request => request.value)
  if (results.length === 0) throw new Error('ModelScope requests failed')
  const uniqueSkills = new Map<string, ModelScopeSkill>()
  for (const result of results) {
    for (const skill of result.skills) {
      if (!isTrustedExternalSkillSource({
        developer: skill.developer,
        externalId: skill.id,
        repository: skill.source_url,
      })) continue
      uniqueSkills.set(skill.id, skill)
    }
  }
  return {
    total: uniqueSkills.size,
    skills: [...uniqueSkills.values()],
  }
}

async function refreshExternalSkills(showMessage = false) {
  externalLoading.value = true
  externalLoadFailed.value = false
  externalSyncProgress.value = '正在同步外部目录'
  try {
    const [matrixRequest, modelScopeRequest] = await Promise.allSettled([
      fetchAllMatrixSkills(),
      fetchHarmonyModelScopeSkills(),
    ])
    const matrixResult = matrixRequest.status === 'fulfilled' ? matrixRequest.value : null
    const modelScopeResult = modelScopeRequest.status === 'fulfilled' ? modelScopeRequest.value : null
    if (!matrixResult && !modelScopeResult) throw new Error('External catalogs unavailable')

    const cachedMatrixSkills = externalSkills.value.filter(skill => skill.source === 'matrix')
    const cachedModelScopeSkills = externalSkills.value.filter(skill => skill.source === 'modelscope')
    const matrixSkills = matrixResult
      ? mergeMatrixSkills(matrixResult.skills.map(matrixSkillToCatalog))
      : cachedMatrixSkills
    const modelScopeSkills = modelScopeResult
      ? modelScopeResult.skills.map(modelScopeSkillToCatalog)
      : cachedModelScopeSkills

    externalLoadFailed.value = !matrixResult || !modelScopeResult
    externalTotals.value = {
      matrix: matrixResult ? matrixSkills.length : externalTotals.value.matrix || matrixSkills.length,
      modelscope: modelScopeResult?.total || externalTotals.value.modelscope || modelScopeSkills.length,
    }
    externalSkills.value = [...matrixSkills, ...modelScopeSkills]
    lastExternalSyncAt.value = new Date().toISOString()
    const cacheSaved = await writeExternalCache({
      version: EXTERNAL_CACHE_VERSION,
      savedAt: lastExternalSyncAt.value,
      totals: { ...externalTotals.value },
      skills: externalSkills.value,
    })
    if (showMessage) {
      if (!cacheSaved) ElMessage.warning('目录已更新，但本地缓存写入失败')
      else if (externalLoadFailed.value) ElMessage.warning('部分目录更新失败，已保留本地缓存')
      else ElMessage.success('外部 Skill 目录已更新')
    }
  } catch {
    externalLoadFailed.value = true
    if (!lastExternalSyncAt.value) {
      externalSkills.value = [...matrixSkillSeeds]
      externalTotals.value = {
        matrix: matrixSkillSeeds.length,
        modelscope: 0,
      }
    }
    if (showMessage) {
      ElMessage.warning(lastExternalSyncAt.value
        ? '目录更新失败，继续使用本地缓存'
        : '外部目录暂时不可用，已显示内置示例')
    }
  } finally {
    externalLoading.value = false
    externalSyncProgress.value = ''
  }
}

async function initializeExternalSkills() {
  const cache = await readExternalCache()
  if (cache) {
    externalSkills.value = cache.skills
    externalTotals.value = cache.totals
    lastExternalSyncAt.value = cache.savedAt
    externalLoadFailed.value = false
    return
  }
  await refreshExternalSkills(false)
}

const lastExternalSyncLabel = computed(() => {
  if (!lastExternalSyncAt.value) return ''
  const date = new Date(lastExternalSyncAt.value)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
})

const catalogSkills = computed<SkillWithMeta[]>(() => {
  const externalKeys = new Set(
    externalSkills.value.map(skill => `${skill.source}:${skill.name.toLowerCase()}`),
  )
  const localOnlySkills = allSkillsWithTags.value.filter(skill =>
    !externalKeys.has(`${skill.source}:${skill.name.toLowerCase()}`),
  )
  return [...localOnlySkills, ...externalSkills.value]
})

// Tag counts
const tagCounts = computed(() => {
  const counts: Record<string, number> = {}
  for (const tag of taskTagNames) counts[tag] = 0
  for (const skill of catalogSkills.value) {
    for (const tag of skill.tags) {
      if (counts[tag] !== undefined) counts[tag]++
    }
  }
  return counts
})

// --- Filters ---
const selectedSubCategories = ref<Set<string>>(new Set())
const selectedTags = ref<Set<string>>(new Set())
const activeBigCategory = ref<string>('')
const selectedCapability = ref<string>('全部')
const selectedSource = ref<'all' | SkillSource>('all')
const sortBy = ref<'default' | 'name' | 'count' | 'favorite'>('default')
const viewMode = ref<'grid' | 'list'>('grid')
const hasActiveFilters = computed(() =>
  selectedCapability.value !== '全部'
  || selectedSource.value !== 'all'
  || selectedTags.value.size > 0
  || Boolean(searchText.value)
)

const capabilityCounts = computed(() => {
  const counts: Record<string, number> = { 全部: catalogSkills.value.length }
  for (const name of capabilityNames) {
    if (name !== '全部') counts[name] = 0
  }
  for (const skill of catalogSkills.value) {
    counts[skill.capability] = (counts[skill.capability] || 0) + 1
  }
  return counts
})

const sourceCounts = computed(() => {
  const counts: Record<string, number> = {
    all: catalogSkills.value.length,
    local: 0,
    matrix: 0,
    modelscope: 0,
  }
  for (const skill of catalogSkills.value) counts[skill.source]++
  return counts
})

function selectBigCategory(bn: string) {
  if (activeBigCategory.value === bn) {
    activeBigCategory.value = ''
    selectedSubCategories.value = new Set()
  } else {
    activeBigCategory.value = bn
    const group = bigCategories.value[bn]
    if (group) {
      selectedSubCategories.value = new Set(group.subCategories.map(c => c.name))
    }
  }
}

// Skills under the active big category
const activeBigCategorySkills = computed<SkillWithMeta[]>(() => {
  if (!activeBigCategory.value) return []
  const group = bigCategories.value[activeBigCategory.value]
  if (!group) return []
  const subCatNames = new Set(group.subCategories.map(c => c.name))
  return allSkillsWithTags.value.filter(s => subCatNames.has(s.categoryName))
})

// Top 5 hot skills under active big category
const hotSkillsInCategory = computed<SkillWithMeta[]>(() => {
  const skills = activeBigCategorySkills.value
  // Sort by workflow first, then by name
  return [...skills]
    .sort((a, b) => Number(b.has_workflow) - Number(a.has_workflow) || a.name.localeCompare(b.name))
    .slice(0, 5)
})

// Tag counts under active big category
const activeCategoryTagCounts = computed(() => {
  const counts: Record<string, number> = {}
  for (const tag of taskTagNames) counts[tag] = 0
  for (const skill of activeBigCategorySkills.value) {
    for (const tag of skill.tags) {
      if (counts[tag] !== undefined) counts[tag]++
    }
  }
  return counts
})

function toggleSubCategory(catName: string) {
  if (selectedSubCategories.value.has(catName)) {
    selectedSubCategories.value.delete(catName)
  } else {
    selectedSubCategories.value.add(catName)
  }
  selectedSubCategories.value = new Set(selectedSubCategories.value)
}

function toggleTag(tag: string) {
  if (selectedTags.value.has(tag)) {
    selectedTags.value.delete(tag)
  } else {
    selectedTags.value.add(tag)
  }
  selectedTags.value = new Set(selectedTags.value)
}

function clearFilters() {
  selectedSubCategories.value = new Set()
  selectedTags.value = new Set()
  searchText.value = ''
  activeBigCategory.value = ''
  selectedCapability.value = '全部'
  selectedSource.value = 'all'
}

// --- Favorites & Download counts (localStorage) ---
const favorites = ref<Map<string, number>>(new Map()) // key -> timestamp
const downloadCounts = ref<Map<string, number>>(new Map()) // key -> count
const failedLogoUrls = ref<Set<string>>(new Set())

const STORAGE_KEY_FAV = 'skill_favorites'
const STORAGE_KEY_DL = 'skill_download_counts'

function skillKey(categoryName: string, skillName: string): string {
  return `${categoryName}/${skillName}`
}

function loadFavorites() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY_FAV)
    if (raw) favorites.value = new Map(JSON.parse(raw))
  } catch { /* ignore */ }
}

function saveFavorites() {
  localStorage.setItem(STORAGE_KEY_FAV, JSON.stringify([...favorites.value.entries()]))
}

function loadDownloadCounts() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY_DL)
    if (raw) downloadCounts.value = new Map(JSON.parse(raw))
  } catch { /* ignore */ }
}

function saveDownloadCounts() {
  localStorage.setItem(STORAGE_KEY_DL, JSON.stringify([...downloadCounts.value.entries()]))
}

function isFavorited(categoryName: string, skillName: string): boolean {
  return favorites.value.has(skillKey(categoryName, skillName))
}

function toggleFavorite(categoryName: string, skillName: string) {
  const key = skillKey(categoryName, skillName)
  if (favorites.value.has(key)) {
    favorites.value.delete(key)
  } else {
    favorites.value.set(key, Date.now())
  }
  favorites.value = new Map(favorites.value)
  saveFavorites()
}

function getDownloadCount(categoryName: string, skillName: string): number {
  return downloadCounts.value.get(skillKey(categoryName, skillName)) || 0
}

function displayDownloadCount(skill: SkillWithMeta): number {
  return skill.isExternal
    ? skill.remoteDownloads || 0
    : getDownloadCount(skill.categoryKey, skill.name)
}

function formatMetric(value?: number): string {
  const amount = value || 0
  if (amount >= 10000) return `${(amount / 10000).toFixed(amount >= 100000 ? 0 : 1)}万`
  if (amount >= 1000) return `${(amount / 1000).toFixed(1)}k`
  return String(amount)
}

function formatDate(value?: string): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' })
}

function hasUsableLogo(skill: SkillWithMeta): boolean {
  return Boolean(skill.logoUrl && !failedLogoUrls.value.has(skill.logoUrl))
}

function handleLogoError(url?: string) {
  if (!url) return
  failedLogoUrls.value.add(url)
  failedLogoUrls.value = new Set(failedLogoUrls.value)
}

function skillAvatarText(skill: SkillWithMeta): string {
  const parts = skill.name.split(/[-_\s/]+/).filter(Boolean)
  if (parts.length > 1) {
    return parts.slice(0, 2).map(part => part[0]).join('').toUpperCase()
  }
  return skill.name.slice(0, 2).toUpperCase()
}

function openSource(skill: SkillWithMeta) {
  if (!skill.address) return
  window.open(skill.address, '_blank', 'noopener,noreferrer')
}

const pullingSkills = ref<Set<string>>(new Set())
const pullProgress = ref<{ visible: boolean; percent: number; message: string; skillName: string }>({
  visible: false, percent: 0, message: '', skillName: '',
})

function isPulling(skill: SkillWithMeta): boolean {
  return pullingSkills.value.has(skill.name)
}

async function handlePullSkill(skill: SkillWithMeta) {
  if (!skill.isExternal) return
  if (isPulling(skill)) return

  const platformLabel = skill.source === 'matrix' ? 'Matrix' : 'ModelScope'
  const repoUrl = skill.homepage || ''
  const alreadyInstalled = localSkillNameSet.value.has(skill.name)

  try {
    if (alreadyInstalled) {
      await ElMessageBox.confirm(
        `Skill「${skill.name}」已安装到本地。\n`
        + '是否重新拉取以更新到最新版本？\n\n'
        + '选择「重新拉取」将覆盖本地已有版本；选择「使用现有」则保持当前版本不变。',
        'Skill 已安装',
        {
          confirmButtonText: '重新拉取',
          cancelButtonText: '使用现有',
          type: 'warning',
          distinguishCancelAndClose: true,
        },
      )
    } else {
      await ElMessageBox.confirm(
        `即将从 ${platformLabel} 平台拉取 Skill「${skill.name}」到本地。\n`
        + (repoUrl
          ? `来源仓库：${repoUrl}\n`
          : '⚠ 该 Skill 未关联 Git 仓库地址，可能无法拉取。\n')
        + `安装位置：Skills/${skill.source}/${skill.name}/\n\n`
        + '拉取完成后，该 Skill 将出现在本地 Skill 列表中，可在流程中直接引用。',
        '安装远端 Skill',
        {
          confirmButtonText: '拉取',
          cancelButtonText: '取消',
          type: 'info',
        },
      )
    }
  } catch (action) {
    // User chose "使用现有" (cancel) or closed the dialog
    if (alreadyInstalled && action === 'cancel') {
      ElMessage.info(`使用本地已安装的 Skill「${skill.name}」。`)
    }
    return
  }

  if (!repoUrl) {
    ElMessage.warning('该 Skill 未关联 Git 仓库地址，无法拉取。请在 Matrix/ModelScope 平台确认其仓库链接。')
    return
  }

  pullingSkills.value.add(skill.name)
  pullingSkills.value = new Set(pullingSkills.value)
  pullProgress.value = {
    visible: true, percent: 0, message: '准备中...', skillName: skill.name,
  }
  try {
    const res = await pullSkillStream(
      {
        platform: skill.source,
        name: skill.name,
        repository: repoUrl,
        remote_id: skill.externalId || '',
        force: alreadyInstalled,
      },
      {
        onProgress: (pct, msg) => {
          pullProgress.value = {
            visible: true,
            percent: pct,
            message: msg,
            skillName: skill.name,
          }
        },
      },
    )
    ElMessage.success(
      `Skill「${skill.name}」已成功拉取到本地（${res.path}），`
      + '现在可以在流程中引用。',
    )
    await loadCategories()
  } catch (e: any) {
    const detail = e?.message || '未知错误'
    let hint = ''
    if (detail.includes('not found') || detail.includes('git')) {
      hint = '\n请检查 Git 是否已安装，以及仓库地址是否可访问。'
    } else if (detail.includes('timed out')) {
      hint = '\n拉取超时，请检查网络连接后重试。'
    } else if (detail.includes('not trusted')) {
      hint = '\n该仓库域名不在受信任列表中，无法拉取。'
    }
    ElMessage.error(`拉取失败: ${detail}${hint}`)
  } finally {
    pullingSkills.value.delete(skill.name)
    pullingSkills.value = new Set(pullingSkills.value)
    pullProgress.value = { visible: false, percent: 0, message: '', skillName: '' }
  }
}

function incrementDownloadCount(categoryName: string, skillName: string) {
  const key = skillKey(categoryName, skillName)
  const count = (downloadCounts.value.get(key) || 0) + 1
  downloadCounts.value.set(key, count)
  downloadCounts.value = new Map(downloadCounts.value)
  saveDownloadCounts()
}

// All skills for right-side card grid
const filteredAllSkills = computed<SkillWithMeta[]>(() => {
  let result = catalogSkills.value
  if (selectedCapability.value !== '全部') {
    result = result.filter(skill => skill.capability === selectedCapability.value)
  }
  if (selectedSource.value !== 'all') {
    result = result.filter(skill => skill.source === selectedSource.value)
  }
  // Filter by selected sub-categories
  if (selectedSubCategories.value.size > 0) {
    result = result.filter(s => selectedSubCategories.value.has(s.categoryName))
  }
  // Filter by selected tags
  if (selectedTags.value.size > 0) {
    result = result.filter(s => s.tags.some(tag => selectedTags.value.has(tag)))
  }
  // Filter by search text
  if (searchText.value) {
    const q = searchText.value.toLowerCase()
    result = result.filter(s =>
      s.name.toLowerCase().includes(q) ||
      s.description.toLowerCase().includes(q) ||
      s.categoryName.toLowerCase().includes(q)
    )
  }
  // Sort: favorited items always on top, sorted by favorite time (newest first)
  const sorted = [...result]
  if (sortBy.value === 'name') {
    sorted.sort((a, b) => a.name.localeCompare(b.name))
  } else if (sortBy.value === 'count') {
    sorted.sort((a, b) => displayDownloadCount(b) - displayDownloadCount(a))
  } else if (sortBy.value === 'favorite') {
    sorted.sort((a, b) => {
      const af = favorites.value.get(skillKey(a.categoryKey, a.name)) || 0
      const bf = favorites.value.get(skillKey(b.categoryKey, b.name)) || 0
      return bf - af
    })
  }
  // Always push favorited to top (unless sortBy is 'favorite' which already handles it)
  if (sortBy.value !== 'favorite') {
    sorted.sort((a, b) => {
      const af = favorites.value.has(skillKey(a.categoryKey, a.name))
      const bf = favorites.value.has(skillKey(b.categoryKey, b.name))
      if (af && !bf) return -1
      if (!af && bf) return 1
      return 0
    })
  }
  return sorted
})

const visibleSkillLimit = ref(120)
const visibleSkills = computed(() => filteredAllSkills.value.slice(0, visibleSkillLimit.value))

function showMoreSkills() {
  visibleSkillLimit.value += 120
}

watch(
  [selectedCapability, selectedSource, selectedTags, searchText, sortBy, viewMode],
  () => { visibleSkillLimit.value = 120 },
  { deep: true },
)

// Editor dialog state
const editorDialogVisible = ref(false)

// Detail page state
const detailVisible = ref(false)
const detailSkill = ref<SkillWithMeta | null>(null)
const detailTab = ref<'detail' | 'files' | 'info'>('detail')
const detailFiles = ref<SkillFile[]>([])
const detailFileContent = ref('')
const detailActiveFile = ref('')
const detailLoading = ref(false)

function openDetail(skill: SkillWithMeta) {
  detailSkill.value = skill
  detailVisible.value = true
  detailTab.value = skill.isExternal ? 'info' : 'detail'
  detailFiles.value = []
  detailFileContent.value = ''
  detailActiveFile.value = ''
  if (skill.isExternal) return
  // Load files
  activeCategory.value = skill.categoryKey
  activeSkill.value = skill.name
  loadDetailFiles(skill.categoryKey, skill.name)
}

async function loadDetailFiles(catName: string, skillName: string) {
  detailLoading.value = true
  try {
    const res = await getSkillFiles(catName, skillName)
    detailFiles.value = res.data.files
    // Auto-load SKILL.md
    const skillMd = detailFiles.value.find(f => f.path === 'SKILL.md')
    if (skillMd) {
      await openDetailFile(catName, skillName, skillMd.path)
    }
  } catch (e) {
    ElMessage.error(t('skills.fileLoadFailed'))
  } finally {
    detailLoading.value = false
  }
}

async function openDetailFile(catName: string, skillName: string, filePath: string) {
  detailActiveFile.value = filePath
  try {
    const res = await readSkillFile(catName, skillName, filePath)
    detailFileContent.value = res.data.content
  } catch (e) {
    ElMessage.error(t('skills.fileReadFailed'))
  }
}

// Base info edit state
const baseInfoDialogVisible = ref(false)
const baseInfoForm = ref({
  name: '',
  description: '',
  categoryName: '',
})

function openBaseInfoEdit() {
  if (!detailSkill.value) return
  baseInfoForm.value = {
    name: detailSkill.value.name,
    description: detailSkill.value.description,
    categoryName: detailSkill.value.categoryKey,
  }
  baseInfoDialogVisible.value = true
}

const baseInfoSaving = ref(false)

async function saveBaseInfo() {
  if (!detailSkill.value) return
  baseInfoSaving.value = true
  try {
    const oldCat = detailSkill.value.categoryKey
    const oldName = detailSkill.value.name
    const res = await updateSkillMeta(oldCat, oldName, {
      new_name: baseInfoForm.value.name !== oldName ? baseInfoForm.value.name : undefined,
      new_category: baseInfoForm.value.categoryName !== detailSkill.value.categoryKey ? baseInfoForm.value.categoryName : undefined,
      description: baseInfoForm.value.description !== detailSkill.value.description ? baseInfoForm.value.description : undefined,
    })
    // Update detail skill in place
    detailSkill.value = {
      ...detailSkill.value,
      name: res.data.name,
      categoryKey: res.data.category,
      description: baseInfoForm.value.description,
    }
    baseInfoDialogVisible.value = false
    ElMessage.success('基础信息已更新')
    // Reload skill list to reflect changes
    await loadCategories()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '保存失败')
  } finally {
    baseInfoSaving.value = false
  }
}

function openEditor(skill: SkillWithMeta) {
  activeCategory.value = skill.categoryKey
  selectSkill(skill.name)
  editorDialogVisible.value = true
}

onMounted(async () => {
  loadFavorites()
  loadDownloadCounts()
  await Promise.all([loadCategories(), initializeExternalSkills()])
})

async function loadCategories() {
  categoryLoading.value = true
  try {
    const res = await getSkills()
    categories.value = res.data.categories
    const keys = Object.keys(categories.value)
    if (keys.length > 0 && !activeCategory.value) {
      activeCategory.value = keys[0]
    }
  } catch (e) {
    ElMessage.error(t('skills.loadFailed'))
  } finally {
    categoryLoading.value = false
  }
}

watch(activeCategory, () => {
  activeSkill.value = ''
  activeFile.value = ''
  fileContent.value = ''
  files.value = []
  if (filteredSkills.value.length > 0) {
    selectSkill(filteredSkills.value[0].name)
  }
})

async function selectSkill(skillName: string) {
  activeSkill.value = skillName
  activeFile.value = ''
  fileContent.value = ''
  modified.value = false
  try {
    const res = await getSkillFiles(activeCategory.value, skillName)
    files.value = res.data.files
    const skillMd = files.value.find(f => f.path === 'SKILL.md')
    if (skillMd) {
      await openFile(skillMd.path)
    }
  } catch (e) {
    ElMessage.error(t('skills.fileLoadFailed'))
  }
}

async function openFile(filePath: string) {
  if (modified.value) {
    if (!confirm(t('skills.unsavedChanges'))) return
  }
  activeFile.value = filePath
  loading.value = true
  try {
    const res = await readSkillFile(activeCategory.value, activeSkill.value, filePath)
    fileContent.value = res.data.content
    modified.value = false
    editorMode.value = 'preview'
  } catch (e) {
    ElMessage.error(t('skills.fileReadFailed'))
  } finally {
    loading.value = false
  }
}

function onContentChange() {
  modified.value = true
}

async function saveFile() {
  if (!activeFile.value || !modified.value || saving.value) return
  saving.value = true
  try {
    const res = await writeSkillFile(activeCategory.value, activeSkill.value, activeFile.value, fileContent.value)
    const file = files.value.find(item => item.path === activeFile.value)
    if (file) file.size = res.data.size
    modified.value = false
    ElMessage.success(t('skills.saved'))
  } catch (e) {
    ElMessage.error(t('skills.saveFailed'))
  } finally {
    saving.value = false
  }
}

function switchEditorMode(mode: 'preview' | 'edit') {
  editorMode.value = mode
}

function handleEditorTab(event: KeyboardEvent) {
  const textarea = event.target as HTMLTextAreaElement
  const start = textarea.selectionStart
  const end = textarea.selectionEnd
  fileContent.value = `${fileContent.value.slice(0, start)}  ${fileContent.value.slice(end)}`
  modified.value = true
  requestAnimationFrame(() => {
    textarea.selectionStart = textarea.selectionEnd = start + 2
  })
}

async function handleDownload(catName?: string, skillName?: string) {
  const cat = catName || activeCategory.value
  const skill = skillName || activeSkill.value
  if (!skill) return
  try {
    const res = await downloadSkill(cat, skill)
    const blob = new Blob([res.data], { type: 'application/zip' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${skill}.zip`
    a.click()
    URL.revokeObjectURL(url)
    incrementDownloadCount(cat, skill)
    ElMessage.success(t('skills.downloadSuccess') || '下载成功')
  } catch (e) {
    ElMessage.error(t('skills.downloadFailed') || '下载失败')
  }
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes}B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)}MB`
}

function fileIcon(name: string): string {
  if (name.endsWith('.md')) return '📄'
  if (name.endsWith('.yaml') || name.endsWith('.yml')) return '⚙️'
  if (name.endsWith('.json')) return '📋'
  if (name.endsWith('.py')) return '🐍'
  return '📎'
}
</script>

<template>
  <div class="ms-page" v-loading="categoryLoading">
    <!-- Left Sidebar -->
    <aside class="ms-sidebar">
      <!-- Title -->
      <div class="sidebar-title">技能库</div>

      <!-- Search -->
      <div class="sidebar-search">
        <el-input v-model="searchText" :placeholder="t('skills.search') || '搜索技能...'" size="small" clearable>
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
      </div>

      <!-- Capability-first navigation -->
      <div class="sidebar-group capability-group">
        <div class="group-header"><span class="group-name">能力分类</span></div>
        <button
          v-for="capability in capabilityNames"
          :key="capability"
          :class="['capability-item', { active: selectedCapability === capability }]"
          @click="selectedCapability = capability"
        >
          <span>{{ capability }}</span>
          <small>{{ capabilityCounts[capability] || 0 }}</small>
        </button>
      </div>

      <!-- Secondary task filters -->
      <div class="sidebar-group hot-group">
        <div class="group-header"><span class="group-name">任务类型</span></div>
        <div class="tag-cloud">
          <button
            v-for="tag in taskTagNames"
            :key="tag"
            :class="['tag-btn', { active: selectedTags.has(tag) }]"
            @click="toggleTag(tag)"
          >
            {{ tag }}
            <small>{{ tagCounts[tag] || 0 }}</small>
          </button>
        </div>
      </div>
    </aside>

    <!-- Right Content -->
    <section class="ms-content">
      <!-- Toolbar -->
      <div class="ms-toolbar">
        <div class="result-count">
          <span class="result-summary"><strong>{{ filteredAllSkills.length }}</strong><span>个技能</span></span>
          <span v-if="externalLoading" class="sync-status syncing">{{ externalSyncProgress }}</span>
          <span v-else-if="externalLoadFailed" class="sync-status warning">部分外部目录暂不可用</span>
          <span v-else-if="lastExternalSyncLabel" class="sync-status">更新于 {{ lastExternalSyncLabel }}</span>
        </div>
        <div class="toolbar-right">
          <el-select v-model="selectedSource" size="small" class="source-select">
            <el-option :label="`全部来源 ${sourceCounts.all}`" value="all" />
            <el-option :label="`本地 ${sourceCounts.local}`" value="local" />
            <el-option :label="`Matrix ${sourceCounts.matrix}/${externalTotals.matrix || sourceCounts.matrix}`" value="matrix" />
            <el-option :label="`ModelScope ${sourceCounts.modelscope}/${externalTotals.modelscope || sourceCounts.modelscope}`" value="modelscope" />
          </el-select>
          <el-select v-model="sortBy" size="small" class="sort-select">
            <el-option label="默认排序" value="default" />
            <el-option label="名称排序" value="name" />
            <el-option label="下载排序" value="count" />
            <el-option label="收藏排序" value="favorite" />
          </el-select>
          <el-button
            size="small"
            :icon="Refresh"
            :loading="externalLoading"
            title="重新同步 Matrix 和 ModelScope"
            @click="refreshExternalSkills(true)"
          >
            更新 Skills
          </el-button>
          <div class="view-toggle">
            <button :class="['view-btn', { active: viewMode === 'grid' }]" @click="viewMode = 'grid'">▦</button>
            <button :class="['view-btn', { active: viewMode === 'list' }]" @click="viewMode = 'list'">☰</button>
          </div>
        </div>
      </div>

      <!-- Active filter tags -->
      <div v-if="hasActiveFilters" class="filter-tags">
        <span class="filter-label">当前筛选</span>
        <el-tag v-if="selectedCapability !== '全部'" closable size="small" @close="selectedCapability = '全部'">{{ selectedCapability }}</el-tag>
        <el-tag v-if="selectedSource !== 'all'" closable size="small" type="info" @close="selectedSource = 'all'">
          {{ selectedSource === 'local' ? '本地' : selectedSource === 'matrix' ? 'Matrix' : 'ModelScope' }}
        </el-tag>
        <el-tag
          v-for="tag in selectedTags"
          :key="'tag-' + tag"
          closable
          size="small"
          type="warning"
          @close="toggleTag(tag)"
        >{{ tag }}</el-tag>
        <el-tag v-if="searchText" closable size="small" type="info" @close="searchText = ''">搜索：{{ searchText }}</el-tag>
        <button class="clear-filter-btn" title="清除全部筛选" @click="clearFilters">
          <el-icon><Close /></el-icon>
          清除
        </button>
      </div>

      <!-- Empty -->
      <el-empty v-if="filteredAllSkills.length === 0" :description="t('skills.noSkills') || '没有匹配的技能'" />

      <!-- Grid view -->
      <div v-else-if="viewMode === 'grid'" class="ms-card-grid">
        <article
          v-for="skill in visibleSkills"
          :key="skill.categoryKey + '/' + skill.name"
          :class="['ms-card', { favorited: isFavorited(skill.categoryKey, skill.name) }]"
          @click="openDetail(skill)"
        >
          <div class="ms-card-top">
            <div class="ms-card-avatar">
              <img
                v-if="hasUsableLogo(skill)"
                :src="skill.logoUrl"
                :alt="skill.name"
                class="ms-card-logo"
                loading="lazy"
                referrerpolicy="no-referrer"
                @error="handleLogoError(skill.logoUrl)"
              />
              <span v-else :class="['avatar-fallback', `avatar-${skill.source}`]">{{ skillAvatarText(skill) }}</span>
            </div>
            <div class="ms-card-title-wrap">
              <h3 class="ms-card-title">{{ skill.name }}</h3>
              <span class="ms-cat-badge">{{ skill.capability }}</span>
            </div>
            <span :class="['source-badge', `source-${skill.source}`]">{{ skill.sourceLabel }}</span>
          </div>
          <p v-if="skill.description" class="ms-card-desc">{{ skill.description }}</p>
          <div class="ms-card-info">
            <span v-if="skill.developer" class="ms-stat-item">{{ skill.developer }}</span>
            <span v-if="skill.isExternal && skill.viewCount !== undefined" class="ms-stat-item">浏览 {{ formatMetric(skill.viewCount) }}</span>
            <span v-if="skill.isExternal && skill.remoteDownloads !== undefined" class="ms-stat-item">下载 {{ formatMetric(skill.remoteDownloads) }}</span>
            <span class="ms-stat-item" v-if="skill.has_workflow">🔧 workflow</span>
            <span class="ms-stat-item" v-if="skill.has_roles">👥 roles</span>
          </div>
          <div class="ms-card-tags">
            <span v-for="tag in skill.tags.slice(0, 3)" :key="tag" class="ms-tag-badge" :class="{ selected: selectedTags.has(tag) }">{{ tag }}</span>
          </div>
          <!-- Bottom action bar -->
          <div class="ms-card-bar">
            <button class="ms-bar-btn" @click.stop="openDetail(skill)" title="详情">
              <el-icon><View /></el-icon>
              详情
            </button>
            <span class="ms-bar-sep">|</span>
            <button class="ms-bar-btn" :class="{ active: isFavorited(skill.categoryKey, skill.name) }" @click.stop="toggleFavorite(skill.categoryKey, skill.name)" title="收藏">
              <svg viewBox="0 0 24 24" width="16" height="16" :fill="isFavorited(skill.categoryKey, skill.name) ? '#e25555' : 'none'" stroke="currentColor" stroke-width="2">
                <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
              </svg>
              {{ favorites.has(skillKey(skill.categoryKey, skill.name)) ? '已收藏' : '收藏' }}
            </button>
            <span class="ms-bar-sep">|</span>
            <button v-if="!skill.isExternal" class="ms-bar-btn" @click.stop="handleDownload(skill.categoryKey, skill.name)" title="下载">
              <el-icon><Download /></el-icon>
              {{ displayDownloadCount(skill) }}
            </button>
            <button v-else class="ms-bar-btn" @click.stop="openSource(skill)" title="打开来源">
              <el-icon><Link /></el-icon>
              来源
            </button>
            <template v-if="skill.isExternal">
              <span class="ms-bar-sep">|</span>
              <button class="ms-bar-btn" :disabled="isPulling(skill)" @click.stop="handlePullSkill(skill)" title="安装到本地">
                <el-icon><Download /></el-icon>
                {{ isPulling(skill) ? '拉取中...' : '安装' }}
              </button>
            </template>
            <span v-if="!skill.isExternal" class="ms-bar-sep">|</span>
            <button v-if="!skill.isExternal" class="ms-bar-btn" @click.stop="openEditor(skill)" title="编辑">
              <el-icon><Edit /></el-icon>
              编辑
            </button>
          </div>
        </article>
      </div>

      <!-- List view -->
      <div v-else class="ms-list">
        <article
          v-for="skill in visibleSkills"
          :key="skill.categoryKey + '/' + skill.name"
          :class="['ms-list-row', { favorited: isFavorited(skill.categoryKey, skill.name) }]"
          @click="openDetail(skill)"
        >
          <span class="ms-list-icon">
            <img
              v-if="hasUsableLogo(skill)"
              :src="skill.logoUrl"
              :alt="skill.name"
              class="ms-card-logo"
              loading="lazy"
              referrerpolicy="no-referrer"
              @error="handleLogoError(skill.logoUrl)"
            />
            <span v-else :class="['avatar-fallback', `avatar-${skill.source}`]">{{ skillAvatarText(skill) }}</span>
          </span>
          <div class="ms-list-main">
            <div class="ms-list-title">
              <strong>{{ skill.name }}</strong>
              <span class="ms-cat-badge">{{ skill.capability }}</span>
              <span :class="['source-badge', `source-${skill.source}`]">{{ skill.sourceLabel }}</span>
            </div>
            <p v-if="skill.description">{{ skill.description }}</p>
          </div>
          <div class="ms-list-tags">
            <span v-for="tag in skill.tags" :key="tag" class="ms-tag-badge small" :class="{ selected: selectedTags.has(tag) }">{{ tag }}</span>
          </div>
          <!-- Bottom action bar -->
          <div class="ms-card-bar">
            <button class="ms-bar-btn" :class="{ active: isFavorited(skill.categoryKey, skill.name) }" @click.stop="toggleFavorite(skill.categoryKey, skill.name)" title="收藏">
              <svg viewBox="0 0 24 24" width="16" height="16" :fill="isFavorited(skill.categoryKey, skill.name) ? '#e25555' : 'none'" stroke="currentColor" stroke-width="2">
                <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
              </svg>
              {{ favorites.has(skillKey(skill.categoryKey, skill.name)) ? '已收藏' : '收藏' }}
            </button>
            <span class="ms-bar-sep">|</span>
            <button v-if="!skill.isExternal" class="ms-bar-btn" @click.stop="handleDownload(skill.categoryKey, skill.name)" title="下载">
              <el-icon><Download /></el-icon>
              {{ displayDownloadCount(skill) }}
            </button>
            <button v-else class="ms-bar-btn" @click.stop="openSource(skill)" title="打开来源">
              <el-icon><Link /></el-icon>
              来源
            </button>
            <template v-if="skill.isExternal">
              <span class="ms-bar-sep">|</span>
              <button class="ms-bar-btn" :disabled="isPulling(skill)" @click.stop="handlePullSkill(skill)" title="安装到本地">
                <el-icon><Download /></el-icon>
                {{ isPulling(skill) ? '拉取中...' : '安装' }}
              </button>
            </template>
            <span v-if="!skill.isExternal" class="ms-bar-sep">|</span>
            <button v-if="!skill.isExternal" class="ms-bar-btn" @click.stop="openEditor(skill)" title="编辑">
              <el-icon><Edit /></el-icon>
              编辑
            </button>
          </div>
        </article>
      </div>

      <div v-if="visibleSkills.length < filteredAllSkills.length" class="load-more-row">
        <el-button @click="showMoreSkills">
          显示更多（{{ visibleSkills.length }}/{{ filteredAllSkills.length }}）
        </el-button>
      </div>
    </section>

    <!-- Editor Dialog -->
    <el-dialog v-model="editorDialogVisible" :title="activeSkill ? `编辑: ${activeSkill}` : '技能编辑器'" width="min(900px, 94vw)" class="skill-editor-dialog" destroy-on-close top="5vh">
      <div class="dialog-body">
        <div class="dialog-file-bar">
          <div class="file-tree-inline">
            <span
              v-for="file in files"
              :key="file.path"
              :class="['file-chip', { active: activeFile === file.path }]"
              @click="file.is_editable && openFile(file.path)"
            >
              {{ fileIcon(file.name) }} {{ file.path }}
              <small>{{ formatSize(file.size) }}</small>
            </span>
            <span v-if="files.length === 0" class="empty-hint">{{ t('common.loading') }}</span>
          </div>
        </div>
        <div class="editor-toolbar" v-if="activeFile">
          <span class="editor-filename">{{ activeFile }}</span>
          <span v-if="modified" class="modified-dot">●</span>
          <div class="mode-switch" role="group">
            <button :class="['mode-btn', { active: editorMode === 'preview' }]" data-testid="skill-preview-button" @click="switchEditorMode('preview')">{{ t('skills.preview') }}</button>
            <button :class="['mode-btn', { active: editorMode === 'edit' }]" data-testid="skill-edit-button" @click="switchEditorMode('edit')">{{ t('skills.edit') }}</button>
          </div>
          <button class="save-btn" data-testid="skill-save-button" :disabled="!modified || saving" @click="saveFile">{{ saving ? t('common.saving') : t('common.save') }}</button>
        </div>
        <div v-if="loading" class="editor-loading">{{ t('common.loading') }}</div>
        <article v-else-if="activeFile && editorMode === 'preview'" :class="['file-preview', { 'markdown-preview': isMarkdownFile }]" data-testid="skill-file-preview" v-html="renderedContent"></article>
        <textarea v-else-if="activeFile && editorMode === 'edit'" v-model="fileContent" class="code-editor" data-testid="skill-file-editor" @input="onContentChange" @keydown.tab.prevent="handleEditorTab" @keydown.ctrl.s.prevent="saveFile" @keydown.meta.s.prevent="saveFile" spellcheck="false"></textarea>
        <div v-else class="editor-empty">{{ t('skills.selectFile') }}</div>
      </div>
    </el-dialog>

    <!-- Detail Dialog -->
    <el-dialog v-model="detailVisible" :title="detailSkill?.name || '技能详情'" width="min(860px, 94vw)" class="skill-detail-dialog" destroy-on-close top="3vh">
      <div v-if="detailSkill" class="detail-page">
        <!-- Header -->
        <div class="detail-header">
          <div class="detail-avatar">
            <img
              v-if="hasUsableLogo(detailSkill)"
              :src="detailSkill.logoUrl"
              :alt="detailSkill.name"
              class="detail-logo"
              referrerpolicy="no-referrer"
              @error="handleLogoError(detailSkill.logoUrl)"
            />
            <span v-else :class="['avatar-fallback', `avatar-${detailSkill.source}`]">{{ skillAvatarText(detailSkill) }}</span>
          </div>
          <div class="detail-title-area">
            <h2 class="detail-title">{{ detailSkill.name }}</h2>
            <div class="detail-meta-row">
              <span class="ms-cat-badge">{{ detailSkill.capability }}</span>
              <span :class="['source-badge', `source-${detailSkill.source}`]">{{ detailSkill.sourceLabel }}</span>
              <span v-for="tag in detailSkill.tags" :key="tag" class="ms-tag-badge">{{ tag }}</span>
              <span class="ms-stat-item" v-if="detailSkill.has_workflow">🔧 workflow</span>
              <span class="ms-stat-item" v-if="detailSkill.has_roles">👥 roles</span>
            </div>
          </div>
          <div class="detail-header-actions">
            <button class="ms-bar-btn" :class="{ active: isFavorited(detailSkill.categoryKey, detailSkill.name) }" @click="toggleFavorite(detailSkill.categoryKey, detailSkill.name)" title="收藏">
              <svg viewBox="0 0 24 24" width="18" height="18" :fill="isFavorited(detailSkill.categoryKey, detailSkill.name) ? '#e25555' : 'none'" stroke="currentColor" stroke-width="2">
                <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
              </svg>
              {{ favorites.has(skillKey(detailSkill.categoryKey, detailSkill.name)) ? '已收藏' : '收藏' }}
            </button>
            <el-button v-if="detailSkill.isExternal" type="primary" size="small" :icon="Link" @click="openSource(detailSkill)">打开来源</el-button>
            <el-button v-if="detailSkill.isExternal" plain size="small" :icon="Download" :loading="isPulling(detailSkill)" @click="handlePullSkill(detailSkill)">{{ isPulling(detailSkill) ? '拉取中...' : '安装到本地' }}</el-button>
            <template v-else>
              <el-button plain size="small" :icon="Edit" @click="openBaseInfoEdit">基础信息编辑</el-button>
              <el-button plain size="small" :icon="Download" @click="handleDownload(detailSkill.categoryKey, detailSkill.name)">下载</el-button>
              <el-button type="primary" size="small" :icon="Edit" @click="detailVisible = false; openEditor(detailSkill)">编辑</el-button>
            </template>
          </div>
        </div>

        <!-- Description -->
        <div v-if="detailSkill.description" class="detail-desc-section">
          <h4>描述</h4>
          <p>{{ detailSkill.description }}</p>
        </div>

        <!-- Info table -->
        <div class="detail-info-table">
          <div class="detail-info-row">
            <span class="info-label">名称</span>
            <span class="info-value">{{ detailSkill.name }}</span>
          </div>
          <div v-if="detailSkill.description" class="detail-info-row">
            <span class="info-label">描述</span>
            <span class="info-value">{{ detailSkill.description }}</span>
          </div>
          <div class="detail-info-row">
            <span class="info-label">分类</span>
            <span class="info-value">{{ detailSkill.capability }}</span>
          </div>
          <div class="detail-info-row">
            <span class="info-label">来源</span>
            <span class="info-value">{{ detailSkill.sourceLabel }}<template v-if="detailSkill.developer"> · {{ detailSkill.developer }}</template></span>
          </div>
          <div v-if="detailSkill.updatedAt" class="detail-info-row">
            <span class="info-label">更新时间</span>
            <span class="info-value">{{ formatDate(detailSkill.updatedAt) }}</span>
          </div>
          <div v-if="detailSkill.address" class="detail-info-row">
            <span class="info-label">来源页面</span>
            <span class="info-value"><a :href="detailSkill.address" target="_blank" class="detail-link">{{ detailSkill.address }}</a></span>
          </div>
          <div v-if="detailSkill.homepage && detailSkill.homepage !== detailSkill.address" class="detail-info-row">
            <span class="info-label">代码仓库</span>
            <span class="info-value"><a :href="detailSkill.homepage" target="_blank" class="detail-link">{{ detailSkill.homepage }}</a></span>
          </div>
        </div>

        <div v-if="detailSkill.isExternal" class="external-summary">
          <div v-if="detailSkill.viewCount !== undefined" class="external-metric">
            <span>浏览量</span>
            <strong>{{ formatMetric(detailSkill.viewCount) }}</strong>
          </div>
          <div v-if="detailSkill.remoteDownloads !== undefined" class="external-metric">
            <span>下载量</span>
            <strong>{{ formatMetric(detailSkill.remoteDownloads) }}</strong>
          </div>
          <div v-if="detailSkill.categoryName !== 'Matrix' && detailSkill.categoryName !== 'ModelScope'" class="external-metric">
            <span>平台分类</span>
            <strong>{{ detailSkill.categoryName }}</strong>
          </div>
          <div v-if="detailSkill.license" class="external-metric">
            <span>许可协议</span>
            <strong>{{ detailSkill.license }}</strong>
          </div>
        </div>

        <!-- Tabs -->
        <el-tabs v-if="!detailSkill.isExternal" v-model="detailTab" class="detail-tabs">
          <el-tab-pane label="详情" name="detail">
            <div v-if="detailLoading" class="editor-loading">{{ t('common.loading') }}</div>
            <article v-else-if="detailActiveFile" class="detail-content markdown-preview" v-html="renderMarkdown(detailFileContent)"></article>
            <el-empty v-else description="无 SKILL.md 内容" />
          </el-tab-pane>

          <el-tab-pane label="文件" name="files">
            <div class="detail-file-list">
              <div
                v-for="file in detailFiles"
                :key="file.path"
                :class="['detail-file-item', { active: detailActiveFile === file.path }]"
                @click="openDetailFile(detailSkill.categoryName, detailSkill.name, file.path)"
              >
                <span>{{ fileIcon(file.name) }}</span>
                <span class="detail-file-name">{{ file.path }}</span>
                <span class="detail-file-size">{{ formatSize(file.size) }}</span>
              </div>
            </div>
            <div v-if="detailActiveFile" style="margin-top:12px">
              <article class="detail-content" v-html="detailActiveFile.endsWith('.md') ? renderMarkdown(detailFileContent) : `<pre class='plain-preview'><code>${detailFileContent}</code></pre>`"></article>
            </div>
          </el-tab-pane>

          <el-tab-pane label="版本信息" name="info">
            <!-- Version info table -->
            <div class="version-section">
              <table class="version-table">
                <thead>
                  <tr>
                    <th>版本号</th>
                    <th>最新版本</th>
                    <th>大小</th>
                    <th>发布说明</th>
                    <th>发布时间</th>
                    <th>SHA256</th>
                    <th>commitID</th>
                    <th>下载</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>v1.0.0</td>
                    <td><el-tag size="small" type="success">最新</el-tag></td>
                    <td>{{ formatSize(detailFiles.reduce((sum, f) => sum + f.size, 0)) }}</td>
                    <td>初始版本发布</td>
                    <td>2026-04-17</td>
                    <td class="sha-cell">a1b2c3d4e5f6...</td>
                    <td class="sha-cell">a1b2c3d</td>
                    <td><el-button size="small" plain :icon="Download" @click="handleDownload(detailSkill.categoryKey, detailSkill.name)">下载</el-button></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </el-tab-pane>
        </el-tabs>
      </div>
    </el-dialog>

    <!-- Base Info Edit Dialog -->
    <el-dialog v-model="baseInfoDialogVisible" title="编辑基础信息" width="min(600px, 92vw)" class="base-info-dialog" destroy-on-close append-to-body>
      <el-form :model="baseInfoForm" label-width="80px" class="base-info-form">
        <el-form-item label="名称">
          <el-input v-model="baseInfoForm.name" placeholder="请输入技能名称" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="baseInfoForm.description" type="textarea" :rows="3" placeholder="请输入描述" />
        </el-form-item>
        <el-form-item label="分类">
          <el-select v-model="baseInfoForm.categoryName" placeholder="请选择分类" style="width:100%">
            <el-option v-for="(cat, catKey) in categories" :key="catKey" :label="cat.name" :value="catKey" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="baseInfoDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="baseInfoSaving" @click="saveBaseInfo">保存</el-button>
      </template>
    </el-dialog>

    <!-- Skill 拉取进度对话框 -->
    <el-dialog
      v-model="pullProgress.visible"
      :show-close="false"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      width="480px"
      title="正在拉取 Skill"
      align-center
    >
      <div style="text-align: center; padding: 10px 0;">
        <p style="margin-bottom: 16px; color: #606266;">{{ pullProgress.skillName }}</p>
        <el-progress
          :percentage="pullProgress.percent"
          :stroke-width="20"
          :text-inside="true"
          striped
          striped-flow
          :status="pullProgress.percent >= 100 ? 'success' : ''"
        />
        <p style="margin-top: 16px; color: #909399; font-size: 13px;">{{ pullProgress.message }}</p>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.ms-page{display:flex;height:100%;background:var(--bg-page,#f5f7fa);overflow:hidden}

/* ---- Left Sidebar ---- */
.ms-sidebar{width:240px;flex-shrink:0;background:#fff;border-right:1px solid var(--border-subtle,#e8eaed);overflow-y:auto;padding:0 0 12px}
.sidebar-title{font-size:16px;font-weight:700;color:var(--text-primary,#1a1a1a);padding:16px 16px 8px;text-align:center}
.sidebar-search{padding:0 12px 12px}

.sidebar-group{padding:8px 0;border-bottom:1px solid var(--border-subtle,#f0f0f0)}
.sidebar-group:last-child{border-bottom:0}
.group-header{display:flex;justify-content:space-between;align-items:center;padding:6px 14px}
.group-name{font-size:13px;font-weight:600;color:var(--text-primary,#1a1a1a)}
.capability-group{padding-bottom:8px}
.capability-item{display:flex;width:100%;align-items:center;justify-content:space-between;min-height:34px;padding:7px 14px;border:0;border-left:3px solid transparent;background:transparent;color:var(--text-secondary,#555);font-size:12px;cursor:pointer;text-align:left}
.capability-item:hover{background:#f7f8fa;color:var(--text-primary,#222)}
.capability-item.active{border-left-color:#0066ff;background:#edf4ff;color:#075fcc;font-weight:600}
.capability-item small{min-width:24px;color:var(--text-muted,#999);font-size:10px;text-align:right}
.capability-item.active small{color:#075fcc}
.group-items{list-style:none;margin:0;padding:0}
.group-item{display:flex;justify-content:space-between;align-items:center;padding:6px 14px 6px 20px;cursor:pointer;font-size:12px;color:var(--text-secondary,#555);transition:background 0.1s}
.group-item:hover{background:rgba(0,0,0,0.02);color:var(--text-primary,#1a1a1a)}
.group-item.active{background:rgba(0,102,255,0.06);color:var(--accent-blue,#0066ff);font-weight:500}
.item-label{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.item-count{font-size:10px;color:var(--text-muted,#aaa)}

/* Tag cloud for 热门任务 */
.hot-group{padding-bottom:4px}
.tag-cloud{display:flex;flex-wrap:wrap;gap:6px;padding:4px 12px}
.tag-btn{display:inline-flex;align-items:center;gap:4px;padding:4px 10px;border:1px solid var(--border-subtle,#e0e0e0);border-radius:16px;background:#fff;color:var(--text-secondary,#555);font-size:11px;cursor:pointer;transition:all 0.15s}
.tag-btn:hover:not(:disabled){border-color:var(--accent-blue,#0066ff);color:var(--accent-blue,#0066ff)}
.tag-btn.active{background:var(--accent-blue,#0066ff);border-color:var(--accent-blue,#0066ff);color:#fff}
.tag-btn.zero{opacity:0.4;cursor:not-allowed}
.tag-btn small{font-size:9px;opacity:0.7}

/* Hot skill items in sidebar */
.hot-skill-items{list-style:none;margin:0;padding:0}
.hot-skill-items li{display:flex;align-items:center;gap:8px;padding:6px 14px;cursor:pointer;font-size:12px;color:var(--text-secondary,#555);transition:background 0.1s}
.hot-skill-items li:hover{background:rgba(0,0,0,0.02);color:var(--text-primary,#1a1a1a)}
.hot-rank{width:18px;height:18px;border-radius:4px;background:#ff6b35;color:#fff;font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center;flex-shrink:0}
.hot-skill-items li:nth-child(n+4) .hot-rank{background:#d0d4d9;color:#fff}
.hot-label{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hot-count{font-size:9px;color:var(--text-muted,#aaa);flex-shrink:0}
.group-count-inline{font-size:11px;color:var(--text-muted,#999);background:rgba(0,0,0,0.05);padding:1px 7px;border-radius:8px}
.group-empty{padding:4px 20px;font-size:11px;color:var(--text-muted,#ccc)}

/* ---- Right Content ---- */
.ms-content{flex:1;overflow-y:auto;padding:16px 24px}
.ms-toolbar{display:flex;justify-content:space-between;align-items:center;gap:16px;min-height:32px;margin-bottom:12px}
.result-count{display:flex;align-items:center;gap:12px;min-width:0;color:var(--text-muted,#888)}
.result-summary{display:inline-flex;align-items:baseline;gap:4px;white-space:nowrap}
.result-summary strong{color:var(--text-primary,#1a1a1a);font-size:20px;line-height:1;font-weight:700}
.result-summary span{font-size:12px;color:#64748b}
.sync-status{display:inline-flex;align-items:center;gap:6px;color:#64748b;font-size:11px;white-space:nowrap}
.sync-status::before{content:'';width:5px;height:5px;border-radius:50%;background:#94a3b8;flex-shrink:0}
.sync-status.syncing{color:#2563eb}
.sync-status.syncing::before{background:#3b82f6}
.sync-status.warning{color:#b45309}
.sync-status.warning::before{background:#d97706}
.toolbar-right{display:flex;align-items:center;gap:10px}
.source-select{width:150px}
.sort-select{width:120px}
.view-toggle{display:flex;border:1px solid var(--border-subtle,#e0e0e0);border-radius:6px;overflow:hidden}
.view-btn{padding:4px 10px;border:none;background:#fff;color:var(--text-muted,#999);cursor:pointer;font-size:14px;line-height:1}
.view-btn.active{background:var(--accent-blue,#0066ff);color:#fff}

.filter-tags{display:flex;align-items:center;flex-wrap:wrap;gap:6px;padding:0 0 10px;margin:-2px 0 14px;border-bottom:1px solid var(--border-subtle,#e8eaed)}
.filter-label{margin-right:2px;color:#94a3b8;font-size:11px;white-space:nowrap}
.clear-filter-btn{display:inline-flex;align-items:center;gap:3px;margin-left:auto;padding:3px 2px;border:0;background:transparent;color:#64748b;font-size:11px;cursor:pointer}
.clear-filter-btn:hover{color:#2563eb}

/* Card grid */
.ms-card-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:14px}
.ms-card{background:#fff;border:1px solid var(--border-subtle,#e8eaed);border-radius:8px;padding:12px 14px;display:flex;flex-direction:column;min-height:174px;cursor:pointer;transition:box-shadow 0.2s,border-color 0.15s}
.ms-card:hover{box-shadow:0 4px 20px rgba(0,0,0,0.08);border-color:#d0d4d9}
.ms-card.favorited{border-color:#e25555;box-shadow:0 2px 12px rgba(226,85,85,0.12)}

.ms-card-avatar{width:36px;height:36px;border-radius:8px;background:#f0f4ff;display:flex;align-items:center;justify-content:center;flex-shrink:0}
.ms-card-icon{font-size:20px;line-height:1}
.ms-card-logo{width:100%;height:100%;border-radius:8px;object-fit:cover}
.avatar-fallback{width:100%;height:100%;border-radius:inherit;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;letter-spacing:0;color:#334155;background:#eef2f7}
.avatar-local{color:#334155;background:#e2e8f0}
.avatar-matrix{color:#9a3412;background:#ffedd5}
.avatar-modelscope{color:#047857;background:#d1fae5}
.ms-card-top{display:flex;align-items:flex-start;gap:8px;margin-bottom:4px}
.ms-card-title-wrap{flex:1;min-width:0}
.ms-card-title{margin:0 0 2px;font-size:14px;font-weight:600;color:var(--text-primary,#1a1a1a);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ms-card-tags{display:flex;flex-wrap:wrap;gap:4px;min-height:18px;margin-bottom:6px}
.ms-card-desc{font-size:11px;color:var(--text-secondary,#666);line-height:1.45;margin:0 0 7px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.ms-card-info{display:flex;align-items:center;gap:8px;min-height:18px;margin-bottom:4px;font-size:11px}
.ms-cat-badge{background:#eef2ff;color:#4f46e5;padding:2px 8px;border-radius:4px;font-size:10px;font-weight:600}
.ms-stat-item{font-size:11px;color:var(--text-muted,#999)}
.source-badge{display:inline-flex;align-items:center;height:20px;padding:0 7px;border:1px solid transparent;border-radius:4px;font-size:9px;font-weight:650;white-space:nowrap}
.source-local{border-color:#cbd5e1;background:#f8fafc;color:#475569}
.source-matrix{border-color:#f5c2a8;background:#fff7ed;color:#b45309}
.source-modelscope{border-color:#a7d7c5;background:#ecfdf5;color:#047857}

/* Bottom action bar */
.ms-card-bar{display:flex;align-items:center;gap:6px;padding-top:6px;border-top:1px solid var(--border-subtle,#f0f0f0);margin-top:auto}
.ms-bar-btn{display:inline-flex;align-items:center;gap:4px;background:none;border:none;cursor:pointer;font-size:12px;color:var(--text-muted,#888);padding:2px 4px;transition:color 0.15s}
.ms-bar-btn:hover{color:var(--accent-blue,#0066ff)}
.ms-bar-btn.active{color:#e25555}
.ms-bar-sep{color:var(--border-subtle,#ddd);font-size:12px;margin:0 2px}

/* Tag badges */
.ms-tag-badge{display:inline-block;padding:1px 7px;border-radius:10px;font-size:9px;font-weight:500;background:#f0f1f3;color:var(--text-secondary,#666)}
.ms-tag-badge.selected{background:#dbeafe;color:#2563eb}
.ms-tag-badge.small{font-size:9px;padding:1px 6px}

/* List view */
.ms-list{display:flex;flex-direction:column;gap:10px}
.ms-list-row{display:flex;align-items:center;background:#fff;border:1px solid var(--border-subtle,#e8eaed);border-radius:10px;padding:14px 18px;cursor:pointer;transition:box-shadow 0.2s,border-color 0.15s}
.ms-list-row:hover{box-shadow:0 2px 12px rgba(0,0,0,0.06);border-color:#d0d4d9}
.ms-list-row.favorited{border-color:#e25555}
.ms-list-icon{font-size:22px;margin-right:14px;flex-shrink:0;width:40px;height:40px;border-radius:10px;background:#f0f4ff;display:flex;align-items:center;justify-content:center}
.ms-list-main{flex:1;min-width:0}
.ms-list-title{display:flex;align-items:center;gap:8px;margin-bottom:4px;flex-wrap:wrap}
.ms-list-title strong{font-size:14px;color:var(--text-primary,#1a1a1a)}
.ms-list-main p{margin:0;font-size:12px;color:var(--text-muted,#888);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ms-list-tags{display:flex;flex-direction:column;gap:3px;align-items:flex-end;flex-shrink:0;margin-right:12px}
.load-more-row{display:flex;justify-content:center;padding:22px 0 8px}

/* ---- Editor Dialog ---- */
.dialog-body{display:flex;flex-direction:column;gap:0}
.dialog-file-bar{padding:0 0 12px;border-bottom:1px solid var(--border-subtle,#eee);margin-bottom:12px}
.file-tree-inline{display:flex;flex-wrap:wrap;gap:6px}
.file-chip{display:inline-flex;align-items:center;gap:5px;padding:5px 10px;border:1px solid var(--border-subtle,#e0e0e0);border-radius:6px;font-size:12px;cursor:pointer;transition:all 0.1s;background:#fff}
.file-chip:hover{border-color:var(--accent-blue,#0066ff);background:rgba(0,102,255,0.04)}
.file-chip.active{border-color:var(--accent-blue,#0066ff);background:rgba(0,102,255,0.08);color:var(--accent-blue,#0066ff)}
.file-chip small{font-size:10px;color:var(--text-muted,#aaa)}

.editor-toolbar{display:flex;align-items:center;gap:8px;padding:6px 0 12px;font-size:12px}
.editor-filename{font-weight:500;font-family:monospace;color:var(--text-primary,#1a1a1a)}
.modified-dot{color:#f59e0b;font-size:16px}
.mode-switch{display:inline-flex;margin-left:auto;padding:2px;border-radius:6px;background:#f1f3f5}
.mode-btn{padding:4px 12px;border:none;border-radius:4px;background:transparent;color:var(--text-muted,#777);font-size:12px;cursor:pointer}
.mode-btn:hover{color:var(--text-primary,#333)}
.mode-btn.active{background:#fff;color:var(--accent-blue,#0066ff);box-shadow:0 1px 3px rgba(0,0,0,0.1)}
.save-btn{padding:4px 12px;font-size:12px;font-weight:500;background:var(--accent-blue,#0066ff);color:#fff;border:none;border-radius:4px;cursor:pointer;transition:opacity 0.15s}
.save-btn:disabled{opacity:0.4;cursor:not-allowed}
.save-btn:not(:disabled):hover{opacity:0.85}

.file-preview{min-height:400px;max-height:60vh;overflow:auto;padding:20px 28px;background:#f8fafc;color:#24292f;border-radius:8px}
.file-preview :deep(.code-preview),.file-preview :deep(.plain-preview){margin:0;padding:16px 20px;border:1px solid #e5e7eb;border-radius:8px;background:#fff;font-family:'SFMono-Regular','Consolas','Liberation Mono',monospace;font-size:13px;line-height:1.65;white-space:pre;overflow:auto}
.markdown-preview{max-width:none;font-size:14px;line-height:1.75}
.markdown-preview :deep(> *){max-width:820px;margin-left:auto;margin-right:auto}
.markdown-preview :deep(h1),.markdown-preview :deep(h2),.markdown-preview :deep(h3){margin-top:1.7em;margin-bottom:0.7em;color:#111827;font-weight:650;line-height:1.3}
.markdown-preview :deep(h1){margin-top:0;padding-bottom:0.35em;border-bottom:1px solid #dfe3e8;font-size:2em}
.markdown-preview :deep(h2){padding-bottom:0.3em;border-bottom:1px solid #e6e9ed;font-size:1.45em}
.markdown-preview :deep(h3){font-size:1.18em}
.markdown-preview :deep(p){margin:0.8em auto}
.markdown-preview :deep(ul),.markdown-preview :deep(ol){padding-left:2em}
.markdown-preview :deep(li + li){margin-top:0.3em}
.markdown-preview :deep(a){color:#0969da;text-decoration:none}
.markdown-preview :deep(a:hover){text-decoration:underline}
.markdown-preview :deep(blockquote){padding:0 1em;border-left:4px solid #d0d7de;color:#57606a}
.markdown-preview :deep(code){padding:0.15em 0.35em;border-radius:4px;background:rgba(175,184,193,0.2);font-family:'SFMono-Regular','Consolas','Liberation Mono',monospace;font-size:0.9em}
.markdown-preview :deep(pre){padding:16px;overflow:auto;border:1px solid #e5e7eb;border-radius:8px;background:#f6f8fa}
.markdown-preview :deep(pre code){padding:0;background:transparent}
.markdown-preview :deep(table){display:block;width:max-content;max-width:100%;overflow:auto;border-spacing:0;border-collapse:collapse}
.markdown-preview :deep(th),.markdown-preview :deep(td){padding:6px 13px;border:1px solid #d0d7de}
.markdown-preview :deep(tr:nth-child(2n)){background:#f6f8fa}
.markdown-preview :deep(.frontmatter-block){margin-bottom:24px;overflow:hidden;border:1px solid #dbe4f0;border-radius:10px;background:#fff}
.markdown-preview :deep(.frontmatter-label){padding:8px 14px;border-bottom:1px solid #dbe4f0;background:#f3f7fc;color:#526173;font-size:11px;font-weight:650;letter-spacing:0.05em;text-transform:uppercase}
.markdown-preview :deep(.frontmatter-block pre){margin:0;border:none;border-radius:0}

.code-editor{min-height:400px;max-height:60vh;width:100%;padding:16px;font-family:'Consolas','Monaco','Courier New',monospace;font-size:13px;line-height:1.6;border:none;outline:none;resize:vertical;background:#1e1e2e;color:#cdd6f4;tab-size:2;border-radius:8px}

.editor-loading,.editor-empty{min-height:400px;display:flex;align-items:center;justify-content:center;color:var(--text-muted,#888);font-size:13px}
.empty-hint{padding:8px 12px;font-size:12px;color:var(--text-muted,#888);text-align:center}

:global(.skill-editor-dialog .el-dialog__body){padding:16px 24px}
:global(.skill-editor-dialog){border-radius:12px}

/* ---- Detail Dialog ---- */
:global(.skill-detail-dialog){border-radius:12px}
:global(.skill-detail-dialog .el-dialog__body){padding:20px 28px;max-height:82vh;overflow-y:auto}
.detail-page{display:flex;flex-direction:column;gap:16px}
.detail-header{display:flex;align-items:flex-start;gap:16px}
.detail-avatar{width:56px;height:56px;border-radius:12px;background:#f0f4ff;display:flex;align-items:center;justify-content:center;font-size:28px;flex-shrink:0}
.detail-logo{width:100%;height:100%;border-radius:12px;object-fit:cover}
.detail-avatar .avatar-fallback{font-size:16px}
.detail-title-area{flex:1;min-width:0}
.detail-title{margin:0 0 6px;font-size:20px;font-weight:700;color:var(--text-primary,#1a1a1a)}
.detail-meta-row{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.detail-header-actions{display:flex;align-items:center;gap:8px;flex-shrink:0}
.detail-desc-section h4{margin:0 0 6px;font-size:14px;font-weight:600;color:var(--text-primary,#1a1a1a)}
.detail-desc-section p{margin:0;font-size:13px;color:var(--text-secondary,#555);line-height:1.6}
.detail-info-table{border:1px solid var(--border-subtle,#e8eaed);border-radius:8px;overflow:hidden}
.detail-info-row{display:flex;border-bottom:1px solid var(--border-subtle,#f0f0f0)}
.detail-info-row:last-child{border-bottom:none}
.info-label{width:120px;flex-shrink:0;padding:8px 12px;font-size:12px;font-weight:600;color:var(--text-muted,#888);background:#fafafa}
.info-value{flex:1;min-width:0;padding:8px 12px;font-size:13px;color:var(--text-primary,#333);overflow-wrap:anywhere}
.detail-tabs{margin-top:4px}
.detail-content{font-size:13px;line-height:1.7;color:var(--text-primary,#333);max-height:400px;overflow-y:auto;padding:12px;background:#fafafa;border-radius:8px}
.detail-content h1{font-size:18px;margin:12px 0 8px}
.detail-content h2{font-size:16px;margin:10px 0 6px}
.detail-content h3{font-size:14px;margin:8px 0 4px}
.detail-content p{margin:6px 0}
.detail-content pre{background:#f5f5f5;padding:8px 12px;border-radius:6px;overflow-x:auto;font-size:12px}
.detail-content code{font-family:monospace;font-size:12px}
.detail-content table{border-collapse:collapse;width:100%;margin:8px 0}
.detail-content th,.detail-content td{border:1px solid #ddd;padding:6px 10px;font-size:12px;text-align:left}
.detail-content th{background:#f0f0f0;font-weight:600}
:global(.plain-preview){background:#f5f5f5;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px;line-height:1.5}
.detail-file-list{display:flex;flex-direction:column;gap:2px;max-height:200px;overflow-y:auto;border:1px solid var(--border-subtle,#e8eaed);border-radius:8px;padding:4px}
.detail-file-item{display:flex;align-items:center;gap:8px;padding:6px 10px;border-radius:6px;cursor:pointer;transition:background 0.15s}
.detail-file-item:hover{background:#f5f7fa}
.detail-file-item.active{background:#e6f0ff;color:#0066ff}
.detail-file-name{flex:1;font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.detail-file-size{font-size:11px;color:var(--text-muted,#aaa)}
.detail-link{color:#0066ff;text-decoration:none;font-size:12px;word-break:break-all}
.detail-link:hover{text-decoration:underline}
.external-summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border:1px solid var(--border-subtle,#e8eaed);border-radius:8px;overflow:hidden}
.external-metric{display:flex;min-width:0;flex-direction:column;gap:4px;padding:12px 14px;border-right:1px solid var(--border-subtle,#e8eaed)}
.external-metric:last-child{border-right:0}
.external-metric span{font-size:11px;color:var(--text-muted,#888)}
.external-metric strong{overflow:hidden;color:var(--text-primary,#222);font-size:13px;text-overflow:ellipsis;white-space:nowrap}
.version-section{margin-top:16px}
.version-title{margin:0 0 8px;font-size:14px;font-weight:600;color:var(--text-primary,#1a1a1a)}
.version-table{width:100%;border-collapse:collapse;font-size:12px}
.version-table th{background:#f5f7fa;color:var(--text-muted,#666);font-weight:600;padding:8px 10px;text-align:left;border:1px solid var(--border-subtle,#e8eaed);white-space:nowrap}
.version-table td{padding:8px 10px;border:1px solid var(--border-subtle,#e8eaed);color:var(--text-primary,#333);vertical-align:middle}
.version-table tbody tr:hover{background:#f9fbfd}
.sha-cell{font-family:monospace;font-size:11px;color:var(--text-muted,#888)}

@media (max-width: 980px){
  .ms-page{display:block;overflow-y:auto}
  .ms-sidebar{width:100%;overflow:visible;border-right:0;border-bottom:1px solid var(--border-subtle,#e8eaed)}
  .sidebar-title{text-align:left}
  .capability-group{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}
  .capability-group .group-header{grid-column:1/-1}
  .ms-content{overflow:visible;padding:14px 16px}
  .ms-toolbar{align-items:flex-start;gap:10px;flex-wrap:wrap}
  .result-count{min-height:28px}
  .toolbar-right{flex-wrap:wrap;justify-content:flex-end;margin-left:auto}
  .ms-card-grid{grid-template-columns:repeat(auto-fill,minmax(280px,1fr))}
  .external-summary{grid-template-columns:repeat(2,minmax(0,1fr))}
  .external-metric:nth-child(2){border-right:0}
  .external-metric:nth-child(-n+2){border-bottom:1px solid var(--border-subtle,#e8eaed)}
}

@media (max-width: 760px){
  .result-count{width:100%;justify-content:space-between}
  .toolbar-right{width:100%;justify-content:flex-start;margin-left:0}
  .source-select{flex:1;min-width:140px}
  .filter-label{width:100%;margin-bottom:2px}
  .detail-header{flex-wrap:wrap}
  .detail-title-area{min-width:calc(100% - 72px)}
  .detail-header-actions{width:100%;justify-content:flex-end;flex-wrap:wrap}
  .info-label{width:88px}
}
</style>
