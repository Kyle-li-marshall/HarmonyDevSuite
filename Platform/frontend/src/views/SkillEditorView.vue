<script setup lang="ts">
import { ref, onMounted, watch, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { getSkills, getSkillFiles, readSkillFile, writeSkillFile, downloadSkill } from '../api'
import { ElMessage, ElInput } from 'element-plus'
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

onMounted(async () => {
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

async function handleDownload() {
  if (!activeSkill.value) return
  try {
    const res = await downloadSkill(activeCategory.value, activeSkill.value)
    const blob = new Blob([res.data], { type: 'application/zip' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${activeSkill.value}.zip`
    a.click()
    URL.revokeObjectURL(url)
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
  <div class="skill-editor">
    <!-- Category Tabs -->
    <div class="category-tabs">
      <button
        v-for="cat in categoryList"
        :key="cat.name"
        :class="['cat-tab', { active: activeCategory === cat.name }]"
        @click="activeCategory = cat.name"
      >
        {{ cat.name }}
        <span class="badge">{{ cat.skill_count }}</span>
      </button>
    </div>

    <div class="editor-body">
      <!-- Skeleton loading -->
      <div v-if="categoryLoading" class="skeleton-container">
        <div class="skill-list">
          <div class="panel-header"><span>{{ t('skills.skills') }}</span></div>
          <div class="search-box">
            <div class="skeleton-bar" style="height: 24px; margin-bottom: 0;"></div>
          </div>
          <div v-for="i in 5" :key="i" class="skill-item skeleton-item">
            <div class="skeleton-bar" style="width: 60%; height: 13px; margin-bottom: 6px;"></div>
            <div class="skeleton-bar" style="width: 90%; height: 11px;"></div>
          </div>
        </div>
        <div class="file-tree">
          <div class="panel-header">{{ t('skills.files') }}</div>
          <div v-for="i in 4" :key="i" class="file-item skeleton-item">
            <div class="skeleton-bar" style="width: 16px; height: 16px; flex-shrink: 0;"></div>
            <div class="skeleton-bar" style="flex: 1; height: 12px;"></div>
          </div>
        </div>
        <div class="editor-pane">
          <div class="skeleton-bar" style="height: 28px; margin: 6px 16px;"></div>
          <div class="skeleton-code-area">
            <div v-for="i in 8" :key="i" class="skeleton-code-line">
              <div class="skeleton-bar" :style="{ width: `${30 + (i * 7) % 60}%`, height: '13px' }"></div>
            </div>
          </div>
        </div>
      </div>

      <template v-else>
      <!-- Left: Skill List -->
      <div class="skill-list">
        <div class="panel-header">
          <span>{{ t('skills.skills') }}</span>
          <button class="download-btn" :disabled="!activeSkill" @click="handleDownload" :title="t('skills.download') || '下载'">
            ⬇
          </button>
        </div>
        <!-- Search box -->
        <div class="search-box">
          <el-input
            v-model="searchText"
            :placeholder="t('skills.search') || '搜索技能...'"
            size="small"
            clearable
          >
            <template #prefix>🔍</template>
          </el-input>
        </div>
        <div
          v-for="skill in filteredSkills"
          :key="skill.name"
          :class="['skill-item', { active: activeSkill === skill.name }]"
          @click="selectSkill(skill.name)"
        >
          <div class="skill-name">{{ skill.name }}</div>
          <div class="skill-desc">{{ skill.description }}</div>
          <div class="skill-badges">
            <span v-if="skill.has_workflow" class="mini-badge">workflow</span>
            <span v-if="skill.has_roles" class="mini-badge">roles</span>
          </div>
        </div>
        <div v-if="filteredSkills.length === 0" class="empty-hint">{{ t('skills.noSkills') }}</div>
      </div>

      <!-- Middle: File Tree -->
      <div class="file-tree">
        <div class="panel-header">{{ t('skills.files') }}</div>
        <div
          v-for="file in files"
          :key="file.path"
          :class="['file-item', { active: activeFile === file.path }]"
          @click="file.is_editable && openFile(file.path)"
        >
          <span class="file-icon">{{ fileIcon(file.name) }}</span>
          <span class="file-name">{{ file.path }}</span>
          <span class="file-size">{{ formatSize(file.size) }}</span>
        </div>
        <div v-if="files.length === 0 && activeSkill" class="empty-hint">{{ t('common.loading') }}</div>
        <div v-if="!activeSkill" class="empty-hint">{{ t('skills.selectSkill') }}</div>
      </div>

      <!-- Right: Editor -->
      <div class="editor-pane">
        <div class="editor-toolbar" v-if="activeFile">
          <span class="editor-filename">{{ activeFile }}</span>
          <span v-if="modified" class="modified-dot">●</span>
          <div class="mode-switch" role="group" :aria-label="t('skills.viewMode')">
            <button
              :class="['mode-btn', { active: editorMode === 'preview' }]"
              data-testid="skill-preview-button"
              @click="switchEditorMode('preview')"
            >
              {{ t('skills.preview') }}
            </button>
            <button
              :class="['mode-btn', { active: editorMode === 'edit' }]"
              data-testid="skill-edit-button"
              @click="switchEditorMode('edit')"
            >
              {{ t('skills.edit') }}
            </button>
          </div>
          <button
            class="save-btn"
            data-testid="skill-save-button"
            :disabled="!modified || saving"
            :title="modified ? t('skills.saveChanges') : t('skills.noChanges')"
            @click="saveFile"
          >
            {{ saving ? t('common.saving') : t('common.save') }}
          </button>
          <span class="save-hint">⌘/Ctrl+S</span>
        </div>
        <div v-if="loading" class="editor-loading">{{ t('common.loading') }}</div>
        <article
          v-else-if="activeFile && editorMode === 'preview'"
          :class="['file-preview', { 'markdown-preview': isMarkdownFile }]"
          data-testid="skill-file-preview"
          v-html="renderedContent"
        ></article>
        <textarea
          v-else-if="activeFile && editorMode === 'edit'"
          v-model="fileContent"
          class="code-editor"
          data-testid="skill-file-editor"
          @input="onContentChange"
          @keydown.tab.prevent="handleEditorTab"
          @keydown.ctrl.s.prevent="saveFile"
          @keydown.meta.s.prevent="saveFile"
          spellcheck="false"
        ></textarea>
        <div v-else class="editor-empty">
          <span v-if="activeSkill">{{ t('skills.selectFile') }}</span>
          <span v-else>{{ t('skills.selectSkill') }}</span>
        </div>
      </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.skill-editor {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--bg-page, #f5f5f5);
}

.category-tabs {
  display: flex;
  gap: 0;
  background: white;
  border-bottom: 1px solid var(--border-subtle, #e5e5e5);
  padding: 0 16px;
  overflow-x: auto;
}

.cat-tab {
  padding: 10px 16px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-muted, #888);
  background: none;
  border: none;
  border-bottom: 2px solid transparent;
  cursor: pointer;
  white-space: nowrap;
  display: flex;
  align-items: center;
  gap: 6px;
  transition: all 0.15s;
}

.cat-tab:hover { color: var(--text-primary, #333); }
.cat-tab.active { color: var(--accent-blue, #0066ff); border-bottom-color: var(--accent-blue, #0066ff); }

.badge {
  font-size: 10px;
  background: rgba(0, 0, 0, 0.06);
  padding: 1px 6px;
  border-radius: 8px;
}
.cat-tab.active .badge { background: rgba(0, 102, 255, 0.1); color: var(--accent-blue, #0066ff); }

.editor-body { flex: 1; display: flex; overflow: hidden; }

.skeleton-container { flex: 1; display: flex; overflow: hidden; }

.skeleton-bar {
  background: linear-gradient(90deg, #eceef1 25%, #f4f5f7 37%, #eceef1 63%);
  background-size: 400% 100%;
  border-radius: 4px;
  animation: skeleton-loading 1.4s ease infinite;
}

@keyframes skeleton-loading {
  0% { background-position: 100% 50%; }
  100% { background-position: 0 50%; }
}

.skeleton-item { pointer-events: none; }

.skeleton-code-area {
  flex: 1;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  background: #1e1e2e;
}

.skeleton-code-line { width: 100%; }

.skill-list {
  width: 260px;
  border-right: 1px solid var(--border-subtle, #e5e5e5);
  background: white;
  overflow-y: auto;
  flex-shrink: 0;
}

.panel-header {
  padding: 8px 12px;
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  color: var(--text-muted, #888);
  letter-spacing: 0.5px;
  border-bottom: 1px solid var(--border-subtle, #e5e5e5);
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.download-btn {
  background: none;
  border: 1px solid var(--border-subtle, #e5e5e5);
  border-radius: 4px;
  padding: 2px 8px;
  font-size: 12px;
  cursor: pointer;
  color: var(--text-muted, #888);
  transition: all 0.15s;
}
.download-btn:hover:not(:disabled) { color: var(--accent-blue, #0066ff); border-color: var(--accent-blue, #0066ff); }
.download-btn:disabled { opacity: 0.3; cursor: not-allowed; }

.search-box { padding: 8px 12px; border-bottom: 1px solid var(--border-subtle, #e5e5e5); }

.skill-item {
  padding: 10px 12px;
  cursor: pointer;
  border-bottom: 1px solid rgba(0, 0, 0, 0.04);
  transition: background 0.1s;
}
.skill-item:hover { background: rgba(0, 0, 0, 0.02); }
.skill-item.active { background: rgba(0, 102, 255, 0.06); border-left: 3px solid var(--accent-blue, #0066ff); }

.skill-name { font-size: 13px; font-weight: 500; color: var(--text-primary, #333); margin-bottom: 2px; }
.skill-desc { font-size: 11px; color: var(--text-muted, #888); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.skill-badges { display: flex; gap: 4px; margin-top: 4px; }
.mini-badge { font-size: 9px; background: rgba(0, 0, 0, 0.05); padding: 1px 5px; border-radius: 3px; color: var(--text-muted, #888); }

.file-tree {
  width: 220px;
  border-right: 1px solid var(--border-subtle, #e5e5e5);
  background: white;
  overflow-y: auto;
  flex-shrink: 0;
}

.file-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  cursor: pointer;
  font-size: 12px;
  transition: background 0.1s;
}
.file-item:hover { background: rgba(0, 0, 0, 0.02); }
.file-item.active { background: rgba(0, 102, 255, 0.06); color: var(--accent-blue, #0066ff); }

.file-icon { font-size: 14px; flex-shrink: 0; }
.file-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.file-size { font-size: 10px; color: var(--text-muted, #888); flex-shrink: 0; }

.editor-pane { flex: 1; display: flex; flex-direction: column; min-width: 0; }

.editor-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 16px;
  background: white;
  border-bottom: 1px solid var(--border-subtle, #e5e5e5);
  font-size: 12px;
}

.editor-filename { font-weight: 500; font-family: monospace; color: var(--text-primary, #333); }
.modified-dot { color: #f59e0b; font-size: 16px; }

.mode-switch {
  display: inline-flex;
  margin-left: auto;
  padding: 2px;
  border-radius: 6px;
  background: #f1f3f5;
}

.mode-btn {
  padding: 4px 12px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--text-muted, #777);
  font-size: 12px;
  cursor: pointer;
}

.mode-btn:hover { color: var(--text-primary, #333); }
.mode-btn.active {
  background: white;
  color: var(--accent-blue, #0066ff);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}

.save-btn {
  padding: 4px 12px;
  font-size: 12px;
  font-weight: 500;
  background: var(--accent-blue, #0066ff);
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  transition: opacity 0.15s;
}
.save-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.save-btn:not(:disabled):hover { opacity: 0.85; }

.save-hint { font-size: 10px; color: var(--text-muted, #888); }

.file-preview {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 24px 32px 56px;
  background: #f8fafc;
  color: #24292f;
}

.file-preview :deep(.code-preview),
.file-preview :deep(.plain-preview) {
  min-height: 100%;
  margin: 0;
  padding: 20px 24px;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  background: white;
  font-family: 'SFMono-Regular', 'Consolas', 'Liberation Mono', monospace;
  font-size: 13px;
  line-height: 1.65;
  white-space: pre;
  overflow: auto;
}

.markdown-preview {
  max-width: none;
  font-size: 14px;
  line-height: 1.75;
}

.markdown-preview :deep(> *) {
  max-width: 920px;
  margin-left: auto;
  margin-right: auto;
}

.markdown-preview :deep(h1),
.markdown-preview :deep(h2),
.markdown-preview :deep(h3) {
  margin-top: 1.7em;
  margin-bottom: 0.7em;
  color: #111827;
  font-weight: 650;
  line-height: 1.3;
}

.markdown-preview :deep(h1) {
  margin-top: 0;
  padding-bottom: 0.35em;
  border-bottom: 1px solid #dfe3e8;
  font-size: 2em;
}

.markdown-preview :deep(h2) {
  padding-bottom: 0.3em;
  border-bottom: 1px solid #e6e9ed;
  font-size: 1.45em;
}

.markdown-preview :deep(h3) { font-size: 1.18em; }
.markdown-preview :deep(p) { margin: 0.8em auto; }
.markdown-preview :deep(ul),
.markdown-preview :deep(ol) { padding-left: 2em; }
.markdown-preview :deep(li + li) { margin-top: 0.3em; }
.markdown-preview :deep(a) { color: #0969da; text-decoration: none; }
.markdown-preview :deep(a:hover) { text-decoration: underline; }
.markdown-preview :deep(blockquote) {
  padding: 0 1em;
  border-left: 4px solid #d0d7de;
  color: #57606a;
}
.markdown-preview :deep(code) {
  padding: 0.15em 0.35em;
  border-radius: 4px;
  background: rgba(175, 184, 193, 0.2);
  font-family: 'SFMono-Regular', 'Consolas', 'Liberation Mono', monospace;
  font-size: 0.9em;
}
.markdown-preview :deep(pre) {
  padding: 16px;
  overflow: auto;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #f6f8fa;
}
.markdown-preview :deep(pre code) { padding: 0; background: transparent; }
.markdown-preview :deep(table) {
  display: block;
  width: max-content;
  max-width: 100%;
  overflow: auto;
  border-spacing: 0;
  border-collapse: collapse;
}
.markdown-preview :deep(th),
.markdown-preview :deep(td) { padding: 6px 13px; border: 1px solid #d0d7de; }
.markdown-preview :deep(tr:nth-child(2n)) { background: #f6f8fa; }
.markdown-preview :deep(.frontmatter-block) {
  margin-bottom: 24px;
  overflow: hidden;
  border: 1px solid #dbe4f0;
  border-radius: 10px;
  background: white;
}
.markdown-preview :deep(.frontmatter-label) {
  padding: 8px 14px;
  border-bottom: 1px solid #dbe4f0;
  background: #f3f7fc;
  color: #526173;
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}
.markdown-preview :deep(.frontmatter-block pre) {
  margin: 0;
  border: none;
  border-radius: 0;
}

.code-editor {
  flex: 1;
  width: 100%;
  padding: 16px;
  font-family: 'Consolas', 'Monaco', 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.6;
  border: none;
  outline: none;
  resize: none;
  background: #1e1e2e;
  color: #cdd6f4;
  tab-size: 2;
}

.editor-loading, .editor-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted, #888);
  font-size: 13px;
}

.empty-hint { padding: 16px 12px; font-size: 12px; color: var(--text-muted, #888); text-align: center; }
</style>
