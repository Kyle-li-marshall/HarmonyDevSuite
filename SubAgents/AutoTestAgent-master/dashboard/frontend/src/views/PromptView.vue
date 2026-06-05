<template>
  <div class="prompt-page">
    <header class="prompt-header">
      <div class="header-left">
        <h1 class="page-title">Prompt管理</h1>
        <span class="prompt-hint">管理分析提示词和执行提示词</span>
      </div>
      <div class="header-actions">
        <UiButton type="primary" @click="handleCreate">
          <IconPlus :size="14" />
          新建提示词
        </UiButton>
      </div>
    </header>

    <div class="tab-bar">
      <button :class="['tab-btn', { 'tab-active': activeTab === 'analysis' }]" @click="switchTab('analysis')">
        分析提示词
      </button>
      <button :class="['tab-btn', { 'tab-active': activeTab === 'exec' }]" @click="switchTab('exec')">
        执行提示词
      </button>
    </div>

    <div class="prompt-layout">
      <aside class="prompt-sidebar">
        <div v-if="activeTab === 'analysis'" class="category-pills">
          <button
            v-for="cat in categories"
            :key="cat.value"
            :class="['pill', { 'pill-active': activeCategory === cat.value }]"
            @click="switchCategory(cat.value)"
          >
            {{ cat.label }}
          </button>
        </div>
        <div v-if="activeTab === 'exec'" class="category-pills">
          <button
            v-for="cat in execCategories"
            :key="cat.value"
            :class="['pill', { 'pill-active': execActiveCategory === cat.value }]"
            @click="switchExecCategory(cat.value)"
          >
            {{ cat.label }}
          </button>
        </div>

        <div class="prompt-list">
          <div v-if="currentLoading" class="list-loading">
            <IconLoading :size="18" />
          </div>
          <div v-else-if="currentList.length === 0" class="list-empty">
            <p>{{ activeTab === 'analysis' ? '暂无提示词' : '暂无可用版本' }}</p>
          </div>

          <template v-if="activeTab === 'analysis'">
            <div
              v-for="p in filteredPrompts"
              :key="p.id"
              :class="['prompt-item', { 'prompt-item-active': selectedId === p.id }]"
              @click="selectPrompt(p)"
            >
              <div class="prompt-item-top">
                <span class="prompt-item-name">{{ p.name }}</span>
                <span v-if="p.is_default" class="default-star" title="默认提示词">★</span>
              </div>
              <div class="prompt-item-meta">
                <span :class="['cat-badge', `cat-${p.category}`]">{{ categoryLabel(p.category) }}</span>
                <span class="prompt-item-date">{{ formatDate(p.updated_at) }}</span>
              </div>
            </div>
          </template>

          <template v-if="activeTab === 'exec'">
            <div
              v-for="v in filteredExecVersions"
              :key="v"
              :class="['prompt-item', { 'prompt-item-active': execSelectedVersion === v }]"
              @click="selectExecVersion(v)"
            >
              <div class="prompt-item-top">
                <span class="prompt-item-name">{{ v }}</span>
                <span v-if="v === execActiveVersion" class="default-star" title="默认版本">★</span>
              </div>
              <div class="prompt-item-meta">
                <span class="cat-badge cat-single">单层执行</span>
                <span class="prompt-item-size">{{ getExecFileInfo(v).sizeText }}</span>
                <span class="prompt-item-date">{{ getExecFileInfo(v).dateText }}</span>
              </div>
            </div>
          </template>
        </div>
      </aside>

      <main class="prompt-editor">
        <div v-if="!hasSelection && !isCreating" class="editor-empty">
          <div class="empty-icon">
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
              <polyline points="14 2 14 8 20 8"/>
              <line x1="16" y1="13" x2="8" y2="13"/>
              <line x1="16" y1="17" x2="8" y2="17"/>
              <polyline points="10 9 9 9 8 9"/>
            </svg>
          </div>
          <p class="empty-title">选择或新建提示词</p>
          <p class="empty-desc">从左侧列表选择一项进行编辑，或点击"新建"创建</p>
        </div>

        <div v-else class="editor-form">
          <div class="form-head">
            <div class="form-title-wrap">
              <h2 class="form-title">{{ editorTitle }}</h2>
              <span v-if="activeTab === 'analysis' && !isCreating && formData.is_default" class="default-badge">默认</span>
              <span v-if="activeTab === 'exec' && execSelectedVersion === execActiveVersion" class="default-badge">默认</span>
            </div>
          </div>

          <div class="form-body">
            <div class="form-row">
              <div class="form-field flex-1">
                <label class="form-label">名称</label>
                <UiInput
                  v-model="currentName"
                  placeholder="输入提示词名称"
                />
              </div>
              <div class="form-field" style="width: 160px">
                <label class="form-label">分类</label>
                <UiSelect
                  v-if="activeTab === 'analysis'"
                  v-model="formData.category"
                  :options="categoryOptions"
                  placeholder="选择分类"
                />
                <UiSelect
                  v-else
                  v-model="execCategory"
                  :options="execCategoryOptions"
                  placeholder="选择分类"
                />
              </div>
            </div>

            <div class="form-field flex-1">
              <label class="form-label">提示词内容</label>
              <UiInput
                v-model="currentContent"
                type="textarea"
                :rows="16"
                placeholder="输入提示词内容..."
              />
            </div>

            <div class="form-field">
              <label class="toggle-row">
                <UiCheckbox
                  v-if="activeTab === 'analysis'"
                  v-model="formData.is_default"
                />
                <UiCheckbox
                  v-else
                  :model-value="execSelectedVersion === execActiveVersion"
                  @update:model-value="handleExecDefaultToggle"
                />
                <span class="toggle-label">设为默认提示词</span>
              </label>
            </div>
          </div>

          <div class="form-actions">
            <div class="actions-left">
              <UiButton v-if="activeTab === 'analysis' && !isCreating" type="danger" size="small" :loading="deleting" @click="handleDelete">
                删除
              </UiButton>
              <span v-if="activeTab === 'exec' && execHasUnsavedChanges" class="unsaved-indicator">未保存的修改</span>
              <span v-if="activeTab === 'exec' && execLastSaved && !execHasUnsavedChanges" class="save-status">上次保存: {{ execLastSaved }}</span>
            </div>
            <div class="actions-right">
              <UiButton @click="cancelEdit">取消</UiButton>
              <UiButton v-if="activeTab === 'exec'" :loading="execLoadingContent" @click="handleExecReload">
                重新加载
              </UiButton>
              <UiButton type="primary" :loading="currentSaving" @click="handleSave">
                {{ currentSaving ? '保存中...' : '保存' }}
              </UiButton>
            </div>
          </div>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { UiButton, UiInput, UiSelect, UiCheckbox, IconPlus, IconLoading, Toast, confirm } from '@/ui'
import type { AnalysisPrompt } from '@/types'
import {
  listAnalysisPrompts,
  createAnalysisPrompt,
  updateAnalysisPrompt,
  deleteAnalysisPrompt,
  setAnalysisPromptDefault,
  getPromptVersions,
  getExecPromptContent,
  updateExecPromptContent,
  getActiveExecPromptVersion,
  setActiveExecPromptVersion,
} from '@/api'

const activeTab = ref<'analysis' | 'exec'>('analysis')

const categories = [
  { label: '全部', value: '' },
  { label: '用例分析', value: 'case' },
  { label: '任务分析', value: 'task' },
]

const categoryOptions = [
  { label: '用例分析', value: 'case' },
  { label: '任务分析', value: 'task' },
]

const execCategories = [
  { label: '全部', value: '' },
  { label: '单层执行', value: 'single' },
]

const execCategoryOptions = [
  { label: '单层执行', value: 'single' },
]

const prompts = ref<AnalysisPrompt[]>([])
const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const activeCategory = ref('')
const selectedId = ref<string | null>(null)
const isCreating = ref(false)

const formData = ref({
  name: '',
  category: 'case' as 'case' | 'task',
  content: '',
  is_default: false,
})

const filteredPrompts = computed(() => {
  if (!activeCategory.value) return prompts.value
  return prompts.value.filter(p => p.category === activeCategory.value)
})

const execVersions = ref<string[]>([])
const execActiveVersion = ref<string>('')
const execActiveCategory = ref('')
const execSelectedVersion = ref<string | null>(null)
const execEditorContent = ref('')
const execOriginalContent = ref('')
const execLoading = ref(false)
const execLoadingContent = ref(false)
const execSaving = ref(false)
const execSettingActive = ref(false)
const execLastSaved = ref('')
const execHasUnsavedChanges = ref(false)
const execIsCreating = ref(false)

interface FileInfo {
  sizeText: string
  dateText: string
}

const execFileInfoCache = ref<Record<string, FileInfo>>({})

function getExecFileInfo(version: string): FileInfo {
  return execFileInfoCache.value[version] || { sizeText: '-', dateText: '-' }
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function formatTimestamp(ts: number): string {
  const d = new Date(ts * 1000)
  const month = d.getMonth() + 1
  const day = d.getDate()
  const hours = d.getHours().toString().padStart(2, '0')
  const minutes = d.getMinutes().toString().padStart(2, '0')
  return `${month}/${day} ${hours}:${minutes}`
}

const filteredExecVersions = computed(() => {
  if (!execActiveCategory.value) return execVersions.value
  return execVersions.value.filter(v => v.startsWith('single_') || execActiveCategory.value === 'single')
})

const execCategory = ref('single')

const currentName = computed({
  get: () => activeTab.value === 'analysis' ? formData.value.name : (execSelectedVersion.value || ''),
  set: (val: string) => {
    if (activeTab.value === 'analysis') formData.value.name = val
    else execSelectedVersion.value = val
  },
})

const currentLoading = computed(() => activeTab.value === 'analysis' ? loading.value : execLoading.value)
const currentSaving = computed(() => activeTab.value === 'analysis' ? saving.value : execSaving.value)
const currentList = computed(() => activeTab.value === 'analysis' ? filteredPrompts.value : filteredExecVersions.value)
const hasSelection = computed(() => activeTab.value === 'analysis' ? (selectedId.value !== null) : (execSelectedVersion.value !== null))
const currentContent = computed({
  get: () => activeTab.value === 'analysis' ? formData.value.content : execEditorContent.value,
  set: (val: string) => {
    if (activeTab.value === 'analysis') formData.value.content = val
    else execEditorContent.value = val
  },
})

const editorTitle = computed(() => {
  if (activeTab.value === 'analysis') {
    return isCreating.value ? '新建提示词' : '编辑提示词'
  }
  if (execIsCreating.value) return '新建版本'
  return execSelectedVersion.value || ''
})

function switchTab(tab: 'analysis' | 'exec') {
  activeTab.value = tab
  if (tab === 'exec' && execVersions.value.length === 0) {
    fetchExecVersions()
    fetchExecActiveVersion()
  }
}

function formatDate(iso: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  return `${d.getMonth() + 1}/${d.getDate()}`
}

function categoryLabel(category: string): string {
  const map: Record<string, string> = { case: '用例分析', task: '任务分析', single: '单层执行' }
  return map[category] || category
}

async function fetchPrompts() {
  loading.value = true
  try {
    prompts.value = await listAnalysisPrompts()
  } catch {
    Toast.error('加载提示词失败')
  } finally {
    loading.value = false
  }
}

function switchCategory(category: string) {
  activeCategory.value = category
  selectedId.value = null
  isCreating.value = false
}

function switchExecCategory(category: string) {
  execActiveCategory.value = category
  execSelectedVersion.value = null
  execIsCreating.value = false
}

function selectPrompt(p: AnalysisPrompt) {
  selectedId.value = p.id
  isCreating.value = false
  formData.value = {
    name: p.name,
    category: p.category,
    content: p.content,
    is_default: p.is_default,
  }
}

function handleCreate() {
  if (activeTab.value === 'analysis') {
    selectedId.value = null
    isCreating.value = true
    formData.value = {
      name: '',
      category: activeCategory.value === 'task' ? 'task' : 'case',
      content: '',
      is_default: false,
    }
  } else {
    execSelectedVersion.value = null
    execIsCreating.value = true
    execEditorContent.value = ''
    execOriginalContent.value = ''
    execHasUnsavedChanges.value = false
  }
}

function cancelEdit() {
  if (activeTab.value === 'analysis') {
    selectedId.value = null
    isCreating.value = false
  } else {
    execSelectedVersion.value = null
    execIsCreating.value = false
  }
}

async function handleExecDefaultToggle(val: boolean) {
  if (val && execSelectedVersion.value) {
    await handleExecSetActive()
  }
}

async function handleSave() {
  if (activeTab.value === 'analysis') {
    await handleAnalysisSave()
  } else {
    await handleExecSave()
  }
}

async function handleAnalysisSave() {
  if (!formData.value.name.trim()) {
    Toast.warning('请输入提示词名称')
    return
  }
  if (!formData.value.content.trim()) {
    Toast.warning('请输入提示词内容')
    return
  }

  saving.value = true
  try {
    if (isCreating.value) {
      const created = await createAnalysisPrompt(formData.value)
      Toast.success('提示词创建成功')
      await fetchPrompts()
      selectedId.value = created.id
      isCreating.value = false
      formData.value = {
        name: created.name,
        category: created.category,
        content: created.content,
        is_default: created.is_default,
      }
    } else if (selectedId.value) {
      const oldPrompt = prompts.value.find(p => p.id === selectedId.value)
      const wasDefault = oldPrompt?.is_default ?? false
      await updateAnalysisPrompt(selectedId.value, formData.value)

      if (formData.value.is_default && !wasDefault) {
        await setAnalysisPromptDefault(selectedId.value)
      }

      Toast.success('提示词保存成功')
      await fetchPrompts()
      const refreshed = prompts.value.find(p => p.id === selectedId.value)
      if (refreshed) {
        formData.value = {
          name: refreshed.name,
          category: refreshed.category,
          content: refreshed.content,
          is_default: refreshed.is_default,
        }
      }
    }
  } catch {
    Toast.error('保存失败')
  } finally {
    saving.value = false
  }
}

async function handleDelete() {
  if (!selectedId.value) return
  try {
    await confirm('确定要删除这个提示词吗？', '删除确认')
  } catch {
    return
  }

  deleting.value = true
  try {
    await deleteAnalysisPrompt(selectedId.value)
    Toast.success('提示词已删除')
    selectedId.value = null
    isCreating.value = false
    await fetchPrompts()
  } catch {
    Toast.error('删除失败')
  } finally {
    deleting.value = false
  }
}

async function fetchExecVersions() {
  execLoading.value = true
  try {
    execVersions.value = await getPromptVersions()
  } catch {
    Toast.error('加载版本列表失败')
  } finally {
    execLoading.value = false
  }
}

async function fetchExecActiveVersion() {
  try {
    const data = await getActiveExecPromptVersion()
    execActiveVersion.value = data.active_version
  } catch {
    Toast.error('获取默认版本失败')
  }
}

async function selectExecVersion(version: string) {
  if (execSelectedVersion.value === version && execEditorContent.value) return

  if (execHasUnsavedChanges.value) {
    try {
      await confirm('当前有未保存的修改，切换版本将丢失修改。是否继续？', '确认切换')
    } catch {
      return
    }
  }

  execSelectedVersion.value = version
  execIsCreating.value = false
  execLoadingContent.value = true
  try {
    const data = await getExecPromptContent(version)
    execEditorContent.value = data.content
    execOriginalContent.value = data.content
    execHasUnsavedChanges.value = false
    execFileInfoCache.value[version] = {
      sizeText: formatFileSize(data.file_size),
      dateText: formatTimestamp(data.modified_at),
    }
  } catch {
    Toast.error('加载提示词内容失败')
  } finally {
    execLoadingContent.value = false
  }
}

async function handleExecSave() {
  if (execIsCreating.value) {
    Toast.warning('新建版本功能暂未实现，请手动在 prompts 目录创建文件')
    return
  }
  if (!execSelectedVersion.value) return
  if (!execEditorContent.value.trim()) {
    Toast.warning('提示词内容不能为空')
    return
  }

  execSaving.value = true
  try {
    await updateExecPromptContent(execSelectedVersion.value, execEditorContent.value)
    const now = new Date()
    execLastSaved.value = `${now.getHours().toString().padStart(2, '0')}:${now.getMinutes().toString().padStart(2, '0')}`
    Toast.success('提示词已保存')
    const data = await getExecPromptContent(execSelectedVersion.value)
    execEditorContent.value = data.content
    execOriginalContent.value = data.content
    execHasUnsavedChanges.value = false
    execFileInfoCache.value[execSelectedVersion.value] = {
      sizeText: formatFileSize(data.file_size),
      dateText: formatTimestamp(data.modified_at),
    }
  } catch {
    Toast.error('保存失败')
  } finally {
    execSaving.value = false
  }
}

async function handleExecReload() {
  if (!execSelectedVersion.value) return
  if (execHasUnsavedChanges.value) {
    try {
      await confirm('当前有未保存的修改，重新加载将丢失修改。是否继续？', '确认重新加载')
    } catch {
      return
    }
  }
  execLoadingContent.value = true
  try {
    const data = await getExecPromptContent(execSelectedVersion.value)
    execEditorContent.value = data.content
    execOriginalContent.value = data.content
    execHasUnsavedChanges.value = false
    execFileInfoCache.value[execSelectedVersion.value] = {
      sizeText: formatFileSize(data.file_size),
      dateText: formatTimestamp(data.modified_at),
    }
    Toast.success('已重新加载')
  } catch {
    Toast.error('重新加载失败')
  } finally {
    execLoadingContent.value = false
  }
}

async function handleExecSetActive() {
  if (!execSelectedVersion.value) return
  try {
    await confirm(`确定要将 ${execSelectedVersion.value} 设为默认版本吗？\n此操作仅影响新任务，不影响运行中的任务。`, '确认切换')
  } catch {
    return
  }

  execSettingActive.value = true
  try {
    await setActiveExecPromptVersion(execSelectedVersion.value)
    execActiveVersion.value = execSelectedVersion.value
    Toast.success('默认版本已更新')
  } catch {
    Toast.error('切换默认版本失败')
  } finally {
    execSettingActive.value = false
  }
}

watch(execEditorContent, (newVal) => {
  if (execSelectedVersion.value && execOriginalContent.value) {
    execHasUnsavedChanges.value = newVal !== execOriginalContent.value
  }
})

onMounted(() => fetchPrompts())
</script>

<style scoped>
.prompt-page {
  padding: 28px 32px;
  min-height: 100%;
  display: flex;
  flex-direction: column;
}

.prompt-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.header-left {
  display: flex;
  align-items: baseline;
  gap: 14px;
}
.page-title {
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.5px;
}
.prompt-hint {
  font-size: 13px;
  color: var(--text-muted);
}
.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.tab-bar {
  display: flex;
  gap: 4px;
  margin-bottom: 20px;
  border-bottom: 1px solid var(--border-subtle);
}
.tab-btn {
  padding: 8px 20px;
  font-size: 14px;
  font-weight: 500;
  color: var(--text-muted);
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  cursor: pointer;
  transition: all 0.15s;
  margin-bottom: -1px;
}
.tab-btn:hover {
  color: var(--text-primary);
}
.tab-active {
  color: var(--accent);
  border-bottom-color: var(--accent);
  font-weight: 600;
}

.prompt-layout {
  flex: 1;
  display: flex;
  gap: 20px;
  min-height: 0;
}

.prompt-sidebar {
  min-width: 280px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 12px 14px;
  background: var(--bg);
  box-sizing: border-box;
  border-right: 1px solid var(--border-subtle);
}

.prompt-editor {
  flex: 1;
  min-width: 0;
  padding-left: 20px;
  display: flex;
  flex-direction: column;
}

.category-pills {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.pill {
  padding: 5px 14px;
  border-radius: 20px;
  font-size: 13px;
  font-weight: 500;
  border: 1px solid var(--border-subtle);
  background: var(--card-bg);
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.15s;
  white-space: nowrap;
}
.pill:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.pill-active {
  background: var(--accent);
  color: #fff;
  border-color: var(--accent);
}
.pill-active:hover {
  color: #fff;
  background: #3d5ad0;
  border-color: #3d5ad0;
}

.prompt-list {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.list-loading {
  display: flex;
  justify-content: center;
  padding: 32px 0;
  color: var(--text-muted);
}
.list-empty {
  text-align: center;
  padding: 32px 0;
  color: var(--text-muted);
  font-size: 13px;
}

.prompt-item {
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: var(--card-bg);
  cursor: pointer;
  transition: all 0.15s;
}
.prompt-item:hover {
  border-color: var(--accent);
}
.prompt-item-active {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.prompt-item-active:hover {
  background: rgba(79, 110, 247, 0.22);
  border-color: var(--accent);
}

.prompt-item-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}
.prompt-item-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}
.default-star {
  color: var(--warning);
  font-size: 14px;
  flex-shrink: 0;
  margin-left: 6px;
}

.prompt-item-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}
.cat-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 10px;
}
.cat-case {
  background: rgba(16, 185, 129, 0.1);
  color: #10b981;
}
.cat-task {
  background: rgba(99, 102, 241, 0.1);
  color: #6366f1;
}
.cat-single {
  background: rgba(14, 165, 233, 0.1);
  color: #0ea5e9;
}
.prompt-item-date,
.prompt-item-size {
  font-size: 12px;
  color: var(--text-muted);
}

.editor-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  gap: 8px;
}
.empty-icon {
  opacity: 0.3;
  margin-bottom: 8px;
}
.empty-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-primary);
}
.empty-desc {
  font-size: 13px;
}

.editor-form {
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  display: flex;
  flex-direction: column;
  height: 100%;
}

.form-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 24px 16px;
  border-bottom: 1px solid var(--border-subtle);
}
.form-title-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
}
.form-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-primary);
  margin: 0;
}
.default-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 10px;
  border-radius: 10px;
  background: rgba(245, 158, 11, 0.1);
  color: #f59e0b;
}
.form-head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.form-body {
  flex: 1;
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  overflow-y: auto;
  justify-content: flex-start;
}

.form-row {
  display: flex;
  gap: 12px;
}
.flex-1 {
  flex: 1;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.form-field.flex-1 textarea {
  flex: 1;
  min-height: 200px;
}
.form-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
  letter-spacing: 0.2px;
}

.toggle-row {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
}
.toggle-label {
  font-size: 14px;
  font-weight: 500;
  color: var(--text-primary);
}

.form-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 24px;
  border-top: 1px solid var(--border-subtle);
}
.actions-left,
.actions-right {
  display: flex;
  align-items: center;
  gap: 8px;
}
.save-status {
  font-size: 12px;
  color: var(--text-muted);
}
.unsaved-indicator {
  font-size: 12px;
  font-weight: 600;
  color: #f59e0b;
}
</style>
