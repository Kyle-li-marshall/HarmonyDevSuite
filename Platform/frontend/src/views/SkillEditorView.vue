<script setup lang="ts">
import { ref, onMounted, watch, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { getSkills, getSkillFiles, readSkillFile, writeSkillFile, downloadSkill, updateSkillMeta } from '../api'
import { ElMessage, ElInput } from 'element-plus'
import { Refresh, Download, Edit, View, Search, Star } from '@element-plus/icons-vue'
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
  has_skill_md: boolean
  has_workflow: boolean
  has_roles: boolean
}

interface Category {
  name: string
  skills: Skill[]
  skill_count: number
}

const categories = ref<Record<string, Category>>({})
const categoryLoading = ref(true)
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
  address: string
  homepage: string
  tags: string[]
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

const allSkillsWithTags = computed<SkillWithMeta[]>(() => {
  const result: SkillWithMeta[] = []
  for (const [catKey, cat] of Object.entries(categories.value)) {
    for (const skill of cat.skills) {
      result.push({
        ...skill,
        categoryName: cat.name,
        categoryKey: catKey,
        address: `https://gitcode.com/openharmony-skills/${skill.name}`,
        homepage: 'https://gitcode.com/HarmonyOS_Skills/harmonyos-agent-skills',
        tags: getSkillTags(skill.name, skill.description, cat.name),
      })
    }
  }
  return result
})

// Tag counts
const tagCounts = computed(() => {
  const counts: Record<string, number> = {}
  for (const tag of taskTagNames) counts[tag] = 0
  for (const skill of allSkillsWithTags.value) {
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
const sortBy = ref<'default' | 'name' | 'count' | 'favorite'>('default')
const viewMode = ref<'grid' | 'list'>('grid')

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
}

// --- Favorites & Download counts (localStorage) ---
const favorites = ref<Map<string, number>>(new Map()) // key -> timestamp
const downloadCounts = ref<Map<string, number>>(new Map()) // key -> count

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

function incrementDownloadCount(categoryName: string, skillName: string) {
  const key = skillKey(categoryName, skillName)
  const count = (downloadCounts.value.get(key) || 0) + 1
  downloadCounts.value.set(key, count)
  downloadCounts.value = new Map(downloadCounts.value)
  saveDownloadCounts()
}

// All skills for right-side card grid
const filteredAllSkills = computed<SkillWithMeta[]>(() => {
  let result = allSkillsWithTags.value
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
    sorted.sort((a, b) => getDownloadCount(b.categoryName, b.name) - getDownloadCount(a.categoryName, a.name))
  } else if (sortBy.value === 'favorite') {
    sorted.sort((a, b) => {
      const af = favorites.value.get(skillKey(a.categoryName, a.name)) || 0
      const bf = favorites.value.get(skillKey(b.categoryName, b.name)) || 0
      return bf - af
    })
  }
  // Always push favorited to top (unless sortBy is 'favorite' which already handles it)
  if (sortBy.value !== 'favorite') {
    sorted.sort((a, b) => {
      const af = favorites.value.has(skillKey(a.categoryName, a.name))
      const bf = favorites.value.has(skillKey(b.categoryName, b.name))
      if (af && !bf) return -1
      if (!af && bf) return 1
      return 0
    })
  }
  return sorted
})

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
  detailTab.value = 'detail'
  detailFiles.value = []
  detailFileContent.value = ''
  detailActiveFile.value = ''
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
  address: '',
  homepage: ''
})

function openBaseInfoEdit() {
  if (!detailSkill.value) return
  baseInfoForm.value = {
    name: detailSkill.value.name,
    description: detailSkill.value.description,
    categoryName: detailSkill.value.categoryKey,
    address: `https://gitcode.com/openharmony-skills/${detailSkill.value.name}`,
    homepage: 'https://gitcode.com/HarmonyOS_Skills/harmonyos-agent-skills'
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
      address: baseInfoForm.value.address,
      homepage: baseInfoForm.value.homepage,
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
  await loadCategories()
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

      <!-- Big Categories: 任务/框架/其他/组织 in one row -->
      <div class="big-cat-row">
        <div
          v-for="bn in bigCategoryNames"
          :key="bn"
          :class="['big-cat-item', { active: activeBigCategory === bn }]"
          @click="selectBigCategory(bn)"
        >
          <span class="big-cat-name">{{ bn }}</span>
          <span class="big-cat-count">{{ bigCategories[bn]?.skill_count || 0 }}</span>
        </div>
      </div>

      <!-- 热门任务 with task tags -->
      <div class="sidebar-group hot-group">
        <div class="group-header"><span class="group-name">🔥 热门任务</span></div>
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
          共 <strong>{{ filteredAllSkills.length }}</strong> 个技能
          <el-button v-if="selectedSubCategories.size > 0 || selectedTags.size > 0 || searchText" text size="small" type="primary" @click="clearFilters">清除筛选</el-button>
        </div>
        <div class="toolbar-right">
          <el-select v-model="sortBy" size="small" class="sort-select">
            <el-option label="默认排序" value="default" />
            <el-option label="名称排序" value="name" />
            <el-option label="下载排序" value="count" />
            <el-option label="收藏排序" value="favorite" />
          </el-select>
          <div class="view-toggle">
            <button :class="['view-btn', { active: viewMode === 'grid' }]" @click="viewMode = 'grid'">▦</button>
            <button :class="['view-btn', { active: viewMode === 'list' }]" @click="viewMode = 'list'">☰</button>
          </div>
        </div>
      </div>

      <!-- Active filter tags -->
      <div v-if="selectedSubCategories.size > 0 || selectedTags.size > 0" class="filter-tags">
        <el-tag
          v-for="catName in selectedSubCategories"
          :key="'cat-' + catName"
          closable
          size="small"
          @close="toggleSubCategory(catName)"
        >{{ catName }}</el-tag>
        <el-tag
          v-for="tag in selectedTags"
          :key="'tag-' + tag"
          closable
          size="small"
          type="warning"
          @close="toggleTag(tag)"
        >{{ tag }}</el-tag>
      </div>

      <!-- Empty -->
      <el-empty v-if="filteredAllSkills.length === 0" :description="t('skills.noSkills') || '没有匹配的技能'" />

      <!-- Grid view -->
      <div v-else-if="viewMode === 'grid'" class="ms-card-grid">
        <article
          v-for="skill in filteredAllSkills"
          :key="skill.categoryName + '/' + skill.name"
          :class="['ms-card', { favorited: isFavorited(skill.categoryName, skill.name) }]"
          @click="openDetail(skill)"
        >
          <div class="ms-card-top">
            <div class="ms-card-avatar">
              <span class="ms-card-icon">{{ skill.has_workflow ? '🔧' : skill.has_roles ? '👥' : '📄' }}</span>
            </div>
            <div class="ms-card-title-wrap">
              <h3 class="ms-card-title">{{ skill.name }}</h3>
              <span class="ms-cat-badge">{{ skill.categoryName }}</span>
            </div>
            <div class="ms-card-tags">
              <span v-for="tag in skill.tags" :key="tag" class="ms-tag-badge" :class="{ selected: selectedTags.has(tag) }">{{ tag }}</span>
            </div>
          </div>
          <p class="ms-card-desc">{{ skill.description }}</p>
          <div class="ms-card-info">
            <span class="ms-stat-item" v-if="skill.has_workflow">🔧 workflow</span>
            <span class="ms-stat-item" v-if="skill.has_roles">👥 roles</span>
          </div>
          <!-- Bottom action bar -->
          <div class="ms-card-bar">
            <button class="ms-bar-btn" @click.stop="openDetail(skill)" title="详情">
              <el-icon><View /></el-icon>
              详情
            </button>
            <span class="ms-bar-sep">|</span>
            <button class="ms-bar-btn" :class="{ active: isFavorited(skill.categoryName, skill.name) }" @click.stop="toggleFavorite(skill.categoryName, skill.name)" title="收藏">
              <svg viewBox="0 0 24 24" width="16" height="16" :fill="isFavorited(skill.categoryName, skill.name) ? '#e25555' : 'none'" stroke="currentColor" stroke-width="2">
                <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
              </svg>
              {{ favorites.has(skillKey(skill.categoryName, skill.name)) ? '已收藏' : '收藏' }}
            </button>
            <span class="ms-bar-sep">|</span>
            <button class="ms-bar-btn" @click.stop="handleDownload(skill.categoryKey, skill.name)" title="下载">
              <el-icon><Download /></el-icon>
              {{ getDownloadCount(skill.categoryKey, skill.name) }}
            </button>
            <span class="ms-bar-sep">|</span>
            <button class="ms-bar-btn" @click.stop="openEditor(skill)" title="编辑">
              <el-icon><Edit /></el-icon>
              编辑
            </button>
          </div>
        </article>
      </div>

      <!-- List view -->
      <div v-else class="ms-list">
        <article
          v-for="skill in filteredAllSkills"
          :key="skill.categoryName + '/' + skill.name"
          :class="['ms-list-row', { favorited: isFavorited(skill.categoryName, skill.name) }]"
          @click="selectSkill(skill.name); activeCategory = skill.categoryName"
        >
          <span class="ms-list-icon">{{ skill.has_workflow ? '🔧' : skill.has_roles ? '👥' : '📄' }}</span>
          <div class="ms-list-main">
            <div class="ms-list-title">
              <strong>{{ skill.name }}</strong>
              <span class="ms-cat-badge">{{ skill.categoryName }}</span>
            </div>
            <p>{{ skill.description }}</p>
          </div>
          <div class="ms-list-tags">
            <span v-for="tag in skill.tags" :key="tag" class="ms-tag-badge small" :class="{ selected: selectedTags.has(tag) }">{{ tag }}</span>
          </div>
          <!-- Bottom action bar -->
          <div class="ms-card-bar">
            <button class="ms-bar-btn" :class="{ active: isFavorited(skill.categoryName, skill.name) }" @click.stop="toggleFavorite(skill.categoryName, skill.name)" title="收藏">
              <svg viewBox="0 0 24 24" width="16" height="16" :fill="isFavorited(skill.categoryName, skill.name) ? '#e25555' : 'none'" stroke="currentColor" stroke-width="2">
                <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
              </svg>
              {{ favorites.has(skillKey(skill.categoryName, skill.name)) ? '已收藏' : '收藏' }}
            </button>
            <span class="ms-bar-sep">|</span>
            <button class="ms-bar-btn" @click.stop="handleDownload(skill.categoryKey, skill.name)" title="下载">
              <el-icon><Download /></el-icon>
              {{ getDownloadCount(skill.categoryKey, skill.name) }}
            </button>
            <span class="ms-bar-sep">|</span>
            <button class="ms-bar-btn" @click.stop="openEditor(skill)" title="编辑">
              <el-icon><Edit /></el-icon>
              编辑
            </button>
          </div>
        </article>
      </div>
    </section>

    <!-- Editor Dialog -->
    <el-dialog v-model="editorDialogVisible" :title="activeSkill ? `编辑: ${activeSkill}` : '技能编辑器'" width="900px" class="skill-editor-dialog" destroy-on-close top="5vh">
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
    <el-dialog v-model="detailVisible" :title="detailSkill?.name || '技能详情'" width="860px" class="skill-detail-dialog" destroy-on-close top="3vh">
      <div v-if="detailSkill" class="detail-page">
        <!-- Header -->
        <div class="detail-header">
          <div class="detail-avatar">{{ detailSkill.has_workflow ? '🔧' : detailSkill.has_roles ? '👥' : '📄' }}</div>
          <div class="detail-title-area">
            <h2 class="detail-title">{{ detailSkill.name }}</h2>
            <div class="detail-meta-row">
              <span class="ms-cat-badge">{{ detailSkill.categoryName }}</span>
              <span v-for="tag in detailSkill.tags" :key="tag" class="ms-tag-badge">{{ tag }}</span>
              <span class="ms-stat-item" v-if="detailSkill.has_workflow">🔧 workflow</span>
              <span class="ms-stat-item" v-if="detailSkill.has_roles">👥 roles</span>
            </div>
          </div>
          <div class="detail-header-actions">
            <button class="ms-bar-btn" :class="{ active: isFavorited(detailSkill.categoryName, detailSkill.name) }" @click="toggleFavorite(detailSkill.categoryName, detailSkill.name)" title="收藏">
              <svg viewBox="0 0 24 24" width="18" height="18" :fill="isFavorited(detailSkill.categoryName, detailSkill.name) ? '#e25555' : 'none'" stroke="currentColor" stroke-width="2">
                <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
              </svg>
              {{ favorites.has(skillKey(detailSkill.categoryName, detailSkill.name)) ? '已收藏' : '收藏' }}
            </button>
            <el-button plain size="small" :icon="Edit" @click="openBaseInfoEdit">基础信息编辑</el-button>
            <el-button plain size="small" :icon="Download" @click="handleDownload(detailSkill.categoryKey, detailSkill.name)">下载</el-button>
            <el-button type="primary" size="small" :icon="Edit" @click="detailVisible = false; openEditor(detailSkill)">编辑</el-button>
          </div>
        </div>

        <!-- Description -->
        <div class="detail-desc-section">
          <h4>描述</h4>
          <p>{{ detailSkill.description }}</p>
        </div>

        <!-- Info table -->
        <div class="detail-info-table">
          <div class="detail-info-row">
            <span class="info-label">名称</span>
            <span class="info-value">{{ detailSkill.name }}</span>
          </div>
          <div class="detail-info-row">
            <span class="info-label">描述</span>
            <span class="info-value">{{ detailSkill.description }}</span>
          </div>
          <div class="detail-info-row">
            <span class="info-label">分类</span>
            <span class="info-value">{{ detailSkill.categoryName }}</span>
          </div>
          <div class="detail-info-row">
            <span class="info-label">地址</span>
            <span class="info-value"><a :href="detailSkill.address" target="_blank" class="detail-link">{{ detailSkill.address }}</a></span>
          </div>
          <div class="detail-info-row">
            <span class="info-label">主页</span>
            <span class="info-value"><a :href="detailSkill.homepage" target="_blank" class="detail-link">{{ detailSkill.homepage }}</a></span>
          </div>
        </div>

        <!-- Tabs -->
        <el-tabs v-model="detailTab" class="detail-tabs">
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
    <el-dialog v-model="baseInfoDialogVisible" title="编辑基础信息" width="600px" class="base-info-dialog" destroy-on-close append-to-body>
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
        <el-form-item label="地址">
          <el-input v-model="baseInfoForm.address" placeholder="请输入仓库地址" />
        </el-form-item>
        <el-form-item label="主页">
          <el-input v-model="baseInfoForm.homepage" placeholder="请输入主页地址" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="baseInfoDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="baseInfoSaving" @click="saveBaseInfo">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.ms-page{display:flex;height:100%;background:var(--bg-page,#f5f7fa);overflow:hidden}

/* ---- Left Sidebar ---- */
.ms-sidebar{width:240px;flex-shrink:0;background:#fff;border-right:1px solid var(--border-subtle,#e8eaed);overflow-y:auto;padding:0 0 12px}
.sidebar-title{font-size:16px;font-weight:700;color:var(--text-primary,#1a1a1a);padding:16px 16px 8px;text-align:center}
.sidebar-search{padding:0 12px 12px}

/* Big category row: 任务/框架/其他/组织 */
.big-cat-row{display:grid;grid-template-columns:repeat(4,1fr);border-bottom:1px solid var(--border-subtle,#f0f0f0)}
.big-cat-item{display:flex;flex-direction:column;align-items:center;padding:10px 4px;cursor:pointer;transition:all 0.15s;border-bottom:2px solid transparent}
.big-cat-item:hover{background:rgba(0,0,0,0.02)}
.big-cat-item.active{background:rgba(0,102,255,0.04);border-bottom-color:var(--accent-blue,#0066ff)}
.big-cat-name{font-size:12px;font-weight:600;color:var(--text-secondary,#555)}
.big-cat-item.active .big-cat-name{color:var(--accent-blue,#0066ff)}
.big-cat-count{font-size:10px;color:var(--text-muted,#aaa);margin-top:2px}
.big-cat-item.active .big-cat-count{color:var(--accent-blue,#0066ff)}

.sidebar-group{padding:8px 0;border-bottom:1px solid var(--border-subtle,#f0f0f0)}
.sidebar-group:last-child{border-bottom:0}
.group-header{display:flex;justify-content:space-between;align-items:center;padding:6px 14px}
.group-name{font-size:13px;font-weight:600;color:var(--text-primary,#1a1a1a)}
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
.ms-toolbar{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px}
.result-count{font-size:13px;color:var(--text-muted,#888)}
.result-count strong{color:var(--text-primary,#1a1a1a);font-size:15px}
.toolbar-right{display:flex;align-items:center;gap:10px}
.sort-select{width:120px}
.view-toggle{display:flex;border:1px solid var(--border-subtle,#e0e0e0);border-radius:6px;overflow:hidden}
.view-btn{padding:4px 10px;border:none;background:#fff;color:var(--text-muted,#999);cursor:pointer;font-size:14px;line-height:1}
.view-btn.active{background:var(--accent-blue,#0066ff);color:#fff}

.filter-tags{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px}

/* Card grid */
.ms-card-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:14px}
.ms-card{background:#fff;border:1px solid var(--border-subtle,#e8eaed);border-radius:12px;padding:12px 14px;display:flex;flex-direction:column;min-height:auto;cursor:pointer;transition:box-shadow 0.2s,border-color 0.15s}
.ms-card:hover{box-shadow:0 4px 20px rgba(0,0,0,0.08);border-color:#d0d4d9}
.ms-card.favorited{border-color:#e25555;box-shadow:0 2px 12px rgba(226,85,85,0.12)}

.ms-card-avatar{width:36px;height:36px;border-radius:8px;background:#f0f4ff;display:flex;align-items:center;justify-content:center;flex-shrink:0}
.ms-card-icon{font-size:20px;line-height:1}
.ms-card-top{display:flex;align-items:flex-start;gap:8px;margin-bottom:4px}
.ms-card-title-wrap{flex:1;min-width:0}
.ms-card-title{margin:0 0 2px;font-size:14px;font-weight:600;color:var(--text-primary,#1a1a1a);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ms-card-tags{display:flex;flex-wrap:wrap;gap:3px;justify-content:flex-end;flex-shrink:0;max-width:40%}
.ms-card-desc{font-size:11px;color:var(--text-secondary,#666);line-height:1.4;margin:0 0 4px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical}
.ms-card-info{display:flex;align-items:center;gap:8px;margin-bottom:4px;font-size:11px}
.ms-cat-badge{background:#eef2ff;color:#4f46e5;padding:2px 8px;border-radius:4px;font-size:10px;font-weight:600}
.ms-stat-item{font-size:11px;color:var(--text-muted,#999)}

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
.info-value{flex:1;padding:8px 12px;font-size:13px;color:var(--text-primary,#333)}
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
.version-section{margin-top:16px}
.version-title{margin:0 0 8px;font-size:14px;font-weight:600;color:var(--text-primary,#1a1a1a)}
.version-table{width:100%;border-collapse:collapse;font-size:12px}
.version-table th{background:#f5f7fa;color:var(--text-muted,#666);font-weight:600;padding:8px 10px;text-align:left;border:1px solid var(--border-subtle,#e8eaed);white-space:nowrap}
.version-table td{padding:8px 10px;border:1px solid var(--border-subtle,#e8eaed);color:var(--text-primary,#333);vertical-align:middle}
.version-table tbody tr:hover{background:#f9fbfd}
.sha-cell{font-family:monospace;font-size:11px;color:var(--text-muted,#888)}
</style>
