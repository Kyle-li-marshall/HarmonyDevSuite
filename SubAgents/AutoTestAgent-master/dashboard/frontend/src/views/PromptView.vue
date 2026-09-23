<template>
  <div class="prompt-page">
    <header class="prompt-header">
      <div class="header-left">
        <h1 class="page-title">Prompt管理</h1>
        <span class="prompt-hint">管理用例和任务分析提示词</span>
      </div>
      <div class="header-actions">
        <UiButton type="primary" @click="handleCreate">
          <IconPlus :size="14" />
          新建提示词
        </UiButton>
      </div>
    </header>

    <div class="prompt-layout">
      <aside class="prompt-sidebar">
        <div class="category-pills">
          <button
            v-for="cat in categories"
            :key="cat.value"
            :class="['pill', { 'pill-active': activeCategory === cat.value }]"
            @click="switchCategory(cat.value)"
          >
            {{ cat.label }}
          </button>
        </div>

        <div class="prompt-list">
          <div v-if="loading" class="list-loading">
            <IconLoading :size="18" />
          </div>
          <div v-else-if="filteredPrompts.length === 0" class="list-empty">
            <p>暂无提示词</p>
          </div>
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
        </div>
      </aside>

      <main class="prompt-editor">
        <div v-if="!selectedId && !isCreating" class="editor-empty">
          <p class="empty-title">选择或新建提示词</p>
          <p class="empty-desc">从左侧列表选择一项进行编辑，或点击“新建”创建</p>
        </div>

        <div v-else class="editor-form">
          <div class="form-head">
            <div class="form-title-wrap">
              <h2 class="form-title">{{ isCreating ? '新建提示词' : '编辑提示词' }}</h2>
              <span v-if="!isCreating && formData.is_default" class="default-badge">默认</span>
            </div>
          </div>

          <div class="form-body">
            <div class="form-row">
              <div class="form-field flex-1">
                <label class="form-label">名称</label>
                <UiInput v-model="formData.name" placeholder="输入提示词名称" />
              </div>
              <div class="form-field category-field">
                <label class="form-label">分类</label>
                <UiSelect v-model="formData.category" :options="categoryOptions" placeholder="选择分类" />
              </div>
            </div>

            <div class="form-field flex-1">
              <label class="form-label">提示词内容</label>
              <UiInput v-model="formData.content" type="textarea" :rows="16" placeholder="输入提示词内容..." />
            </div>

            <div class="form-field">
              <label class="toggle-row">
                <UiCheckbox v-model="formData.is_default" />
                <span class="toggle-label">设为默认提示词</span>
              </label>
            </div>
          </div>

          <div class="form-actions">
            <div class="actions-left">
              <UiButton v-if="!isCreating" type="danger" size="small" :loading="deleting" @click="handleDelete">
                删除
              </UiButton>
            </div>
            <div class="actions-right">
              <UiButton @click="cancelEdit">取消</UiButton>
              <UiButton type="primary" :loading="saving" @click="handleSave">
                {{ saving ? '保存中...' : '保存' }}
              </UiButton>
            </div>
          </div>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { UiButton, UiCheckbox, UiInput, UiSelect, IconLoading, IconPlus, Toast, confirm } from '@/ui'
import type { AnalysisPrompt } from '@/types'
import {
  createAnalysisPrompt,
  deleteAnalysisPrompt,
  listAnalysisPrompts,
  setAnalysisPromptDefault,
  updateAnalysisPrompt,
} from '@/api'

const categories = [
  { label: '全部', value: '' },
  { label: '用例分析', value: 'case' },
  { label: '任务分析', value: 'task' },
]

const categoryOptions = [
  { label: '用例分析', value: 'case' },
  { label: '任务分析', value: 'task' },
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

function formatDate(iso: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  return `${d.getMonth() + 1}/${d.getDate()}`
}

function categoryLabel(category: string): string {
  const map: Record<string, string> = { case: '用例分析', task: '任务分析' }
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
  selectedId.value = null
  isCreating.value = true
  formData.value = {
    name: '',
    category: activeCategory.value === 'task' ? 'task' : 'case',
    content: '',
    is_default: false,
  }
}

function cancelEdit() {
  selectedId.value = null
  isCreating.value = false
}

async function handleSave() {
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
      selectPrompt(created)
      return
    }

    if (!selectedId.value) return
    const oldPrompt = prompts.value.find(p => p.id === selectedId.value)
    const wasDefault = oldPrompt?.is_default ?? false
    await updateAnalysisPrompt(selectedId.value, formData.value)
    if (formData.value.is_default && !wasDefault) {
      await setAnalysisPromptDefault(selectedId.value)
    }

    Toast.success('提示词保存成功')
    await fetchPrompts()
    const refreshed = prompts.value.find(p => p.id === selectedId.value)
    if (refreshed) selectPrompt(refreshed)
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

onMounted(fetchPrompts)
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
  margin-bottom: 20px;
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
}

.prompt-hint {
  font-size: 13px;
  color: var(--text-muted);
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
}

.prompt-item:hover,
.prompt-item-active {
  border-color: var(--accent);
}

.prompt-item-active {
  background: var(--accent-soft);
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
}

.default-star {
  color: var(--warning);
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

.prompt-item-date {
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

.form-body {
  flex: 1;
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  overflow-y: auto;
}

.form-row {
  display: flex;
  gap: 12px;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.category-field {
  width: 160px;
  flex-shrink: 0;
}

.flex-1 {
  flex: 1;
  min-width: 0;
}

.form-field.flex-1 :deep(textarea) {
  flex: 1;
  min-height: 200px;
}

.form-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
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
</style>
