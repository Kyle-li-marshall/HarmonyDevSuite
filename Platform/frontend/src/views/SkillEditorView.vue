<script setup lang="ts">
import { ref, onMounted, watch, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { getSkills, getSkillFiles, readSkillFile, writeSkillFile } from '../api'
import { ElMessage } from 'element-plus'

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
const activeCategory = ref<string>('')
const activeSkill = ref<string>('')
const files = ref<SkillFile[]>([])
const activeFile = ref<string>('')
const fileContent = ref<string>('')
const saving = ref(false)
const loading = ref(false)
const modified = ref(false)

const categoryList = computed(() => Object.values(categories.value))
const currentSkills = computed(() => {
  const cat = categories.value[activeCategory.value]
  return cat ? cat.skills : []
})

onMounted(async () => {
  await loadCategories()
})

async function loadCategories() {
  try {
    const res = await getSkills()
    categories.value = res.data.categories
    const keys = Object.keys(categories.value)
    if (keys.length > 0 && !activeCategory.value) {
      activeCategory.value = keys[0]
    }
  } catch (e) {
    ElMessage.error(t('skills.loadFailed'))
  }
}

watch(activeCategory, () => {
  activeSkill.value = ''
  activeFile.value = ''
  fileContent.value = ''
  files.value = []
  if (currentSkills.value.length > 0) {
    selectSkill(currentSkills.value[0].name)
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
    // Auto-select SKILL.md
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
  if (!activeFile.value || saving.value) return
  saving.value = true
  try {
    await writeSkillFile(activeCategory.value, activeSkill.value, activeFile.value, fileContent.value)
    modified.value = false
    ElMessage.success(t('skills.saved'))
  } catch (e) {
    ElMessage.error(t('skills.saveFailed'))
  } finally {
    saving.value = false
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
      <!-- Left: Skill List -->
      <div class="skill-list">
        <div class="panel-header">{{ t('skills.skills') }}</div>
        <div
          v-for="skill in currentSkills"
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
        <div v-if="currentSkills.length === 0" class="empty-hint">{{ t('skills.noSkills') }}</div>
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
          <button class="save-btn" :disabled="!modified || saving" @click="saveFile">
            {{ saving ? t('common.saving') : t('common.save') }}
          </button>
          <span class="save-hint">Ctrl+S</span>
        </div>
        <div v-if="loading" class="editor-loading">{{ t('common.loading') }}</div>
        <textarea
          v-else-if="activeFile"
          class="code-editor"
          :value="fileContent"
          @input="onContentChange(); fileContent = ($event.target as HTMLTextAreaElement).value"
          @keydown.ctrl.s.prevent="saveFile"
          @keydown.meta.s.prevent="saveFile"
          spellcheck="false"
        ></textarea>
        <div v-else class="editor-empty">
          <span v-if="activeSkill">{{ t('skills.selectFile') }}</span>
          <span v-else>{{ t('skills.selectSkill') }}</span>
        </div>
      </div>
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

/* Category Tabs */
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

.cat-tab:hover {
  color: var(--text-primary, #333);
}

.cat-tab.active {
  color: var(--accent-blue, #0066ff);
  border-bottom-color: var(--accent-blue, #0066ff);
}

.badge {
  font-size: 10px;
  background: rgba(0, 0, 0, 0.06);
  padding: 1px 6px;
  border-radius: 8px;
}

.cat-tab.active .badge {
  background: rgba(0, 102, 255, 0.1);
  color: var(--accent-blue, #0066ff);
}

/* Body */
.editor-body {
  flex: 1;
  display: flex;
  overflow: hidden;
}

/* Skill List */
.skill-list {
  width: 240px;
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
}

.skill-item {
  padding: 10px 12px;
  cursor: pointer;
  border-bottom: 1px solid rgba(0, 0, 0, 0.04);
  transition: background 0.1s;
}

.skill-item:hover {
  background: rgba(0, 0, 0, 0.02);
}

.skill-item.active {
  background: rgba(0, 102, 255, 0.06);
  border-left: 3px solid var(--accent-blue, #0066ff);
}

.skill-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary, #333);
  margin-bottom: 2px;
}

.skill-desc {
  font-size: 11px;
  color: var(--text-muted, #888);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.skill-badges {
  display: flex;
  gap: 4px;
  margin-top: 4px;
}

.mini-badge {
  font-size: 9px;
  background: rgba(0, 0, 0, 0.05);
  padding: 1px 5px;
  border-radius: 3px;
  color: var(--text-muted, #888);
}

/* File Tree */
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

.file-item:hover {
  background: rgba(0, 0, 0, 0.02);
}

.file-item.active {
  background: rgba(0, 102, 255, 0.06);
  color: var(--accent-blue, #0066ff);
}

.file-icon {
  font-size: 14px;
  flex-shrink: 0;
}

.file-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-size {
  font-size: 10px;
  color: var(--text-muted, #888);
  flex-shrink: 0;
}

/* Editor Pane */
.editor-pane {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.editor-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 16px;
  background: white;
  border-bottom: 1px solid var(--border-subtle, #e5e5e5);
  font-size: 12px;
}

.editor-filename {
  font-weight: 500;
  font-family: monospace;
  color: var(--text-primary, #333);
}

.modified-dot {
  color: #f59e0b;
  font-size: 16px;
}

.save-btn {
  margin-left: auto;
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

.save-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.save-btn:not(:disabled):hover {
  opacity: 0.85;
}

.save-hint {
  font-size: 10px;
  color: var(--text-muted, #888);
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

.editor-loading,
.editor-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted, #888);
  font-size: 13px;
}

.empty-hint {
  padding: 16px 12px;
  font-size: 12px;
  color: var(--text-muted, #888);
  text-align: center;
}
</style>
