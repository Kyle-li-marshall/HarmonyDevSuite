<template>
  <UiModal v-model="visible" width="80vw" class="edit-plan-dialog" @close="handleClose">
    <template #header>
      <div class="dialog-header" style="flex:1;padding-right:40px">
        <div class="dialog-icon" :style="readonly && category ? { background: getCardColor(category) + '14', color: getCardColor(category) } : {}">
          <svg v-if="!readonly" width="18" height="18" viewBox="0 0 14 14" fill="none"><path d="M10.5 1.5l2 2L4 12H2v-2l8.5-8.5z" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
          <span v-else style="font-weight:600;font-size:16px">{{ category?.charAt(0).toUpperCase() }}</span>
        </div>
        <div style="flex:1">
          <h3>{{ readonly ? '查看用例' : '编辑用例集' }}</h3>
          <p class="dialog-sub">{{ readonly ? `${cases.length} 个测试用例` : originalFilename }}</p>
        </div>
        <div v-if="!readonly" class="edit-category-inline">
          <label class="ui-form-label" style="margin-bottom:0;margin-right:8px;white-space:nowrap">计划名</label>
          <UiInput v-model="category" placeholder="计划名称" style="width:200px" />
        </div>
        <button v-if="readonly" class="toggle-original-btn" :class="{ active: showOriginalContent }" @click="showOriginalContent = !showOriginalContent">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
            <path v-if="!showOriginalContent" d="M1 7s2.5-4.5 6-4.5S13 7 13 7s-2.5 4.5-6 4.5S1 7 1 7z" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/>
            <circle v-if="!showOriginalContent" cx="7" cy="7" r="2" stroke="currentColor" stroke-width="1.2"/>
            <path v-else d="M1 7s2.5-4.5 6-4.5S13 7 13 7s-2.5 4.5-6 4.5S1 7 1 7z" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/>
            <circle v-if="showOriginalContent" cx="7" cy="7" r="2" stroke="currentColor" stroke-width="1.2"/>
            <path v-if="showOriginalContent" d="M2 2l10 10" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/>
          </svg>
          {{ showOriginalContent ? '隐藏原始内容' : '显示原始内容' }}
        </button>
      </div>
    </template>

    <div :class="['edit-panels', { 'edit-panels-single': readonly }]">
      <div class="edit-panel edit-panel-current">
        <div class="edit-panel-header">
          <span class="edit-panel-title">
            {{ readonly ? '用例列表' : '当前用例' }}
            <span class="edit-panel-count">{{ readonly ? cases.length : currentCases.length }}</span>
          </span>
          <div class="edit-panel-actions">
            <div class="edit-search-mini">
              <svg width="13" height="13" viewBox="0 0 15 15" fill="none"><circle cx="6.5" cy="6.5" r="5" stroke="currentColor" stroke-width="1.4"/><path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>
              <input v-model="caseSearch" type="text" placeholder="搜索..." class="edit-search-input-mini" />
            </div>
          </div>
        </div>
        <div class="edit-case-list">
          <div v-if="readonly" class="readonly-case-list">
            <div v-if="filteredReadonlyCases.length === 0" class="edit-case-empty">
              <span>{{ cases.length === 0 ? '暂无用例' : '无匹配结果' }}</span>
            </div>
            <div
              v-for="(row, idx) in filteredReadonlyCases"
              :key="'ro-' + idx"
              class="readonly-case-card"
            >
              <div class="ro-card-top">
                <div class="ro-card-app-row">
                  <span class="ro-card-avatar" :style="{ background: getCardColor(row.domain || row.app_name) + '18', color: getCardColor(row.domain || row.app_name) }">{{ (row.app_name || '?').charAt(0) }}</span>
                  <div class="ro-card-app-info">
                    <span class="ro-card-app-name">{{ row.app_name }}</span>
                    <span v-if="row.bundle_name" class="ro-card-bundle">{{ row.bundle_name }}</span>
                  </div>
                </div>
                <span v-if="row.domain" class="ro-domain-badge" :style="{ background: getCardColor(row.domain) + '14', color: getCardColor(row.domain), borderColor: getCardColor(row.domain) + '30' }">{{ row.domain }}</span>
              </div>
              <div class="ro-card-body">
                <div v-if="showOriginalContent" class="ro-card-section">
                  <span class="ro-card-label">原始内容</span>
                  <p class="ro-card-content">{{ row.original_content }}</p>
                </div>
                <div v-if="row.test_steps" class="ro-card-section">
                  <span class="ro-card-label">测试步骤</span>
                  <p class="ro-card-content ro-card-steps">{{ row.test_steps }}</p>
                </div>
              </div>
            </div>
          </div>
          <template v-else>
            <div v-if="filteredCurrentCases.length === 0" class="edit-case-empty">
              <span>{{ currentCases.length === 0 ? '所有用例已移除' : '无匹配结果' }}</span>
            </div>
            <div
              v-for="(row, idx) in filteredCurrentCases"
              :key="'cur-' + idx"
              :class="['edit-case-item', { 'case-added': isNewCase(row), 'drag-over': dragOverIndex === idx }]"
              draggable="true"
              @dragstart="onDragStart($event, idx)"
              @dragover.prevent="onDragOver(idx)"
              @drop="onDragDrop($event, idx)"
              @dragend="dragIndex = null; dragOverIndex = null"
            >
              <div class="edit-case-drag" title="拖拽排序">
                <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><circle cx="4" cy="3" r="1" fill="currentColor"/><circle cx="8" cy="3" r="1" fill="currentColor"/><circle cx="4" cy="6" r="1" fill="currentColor"/><circle cx="8" cy="6" r="1" fill="currentColor"/><circle cx="4" cy="9" r="1" fill="currentColor"/><circle cx="8" cy="9" r="1" fill="currentColor"/></svg>
              </div>
              <span class="edit-case-idx">{{ idx + 1 }}</span>
              <div class="edit-case-info">
                <div class="edit-case-main">
                  <span class="edit-case-content">{{ row.original_content }}</span>
                </div>
                <div class="edit-case-meta">
                  <UiTag v-if="row.app_name" size="small">{{ row.app_name }}</UiTag>
                  <span class="domain-label">{{ row.domain }}</span>
                  <span v-if="row.test_steps" class="edit-case-steps">{{ row.test_steps }}</span>
                </div>
              </div>
              <span v-if="isNewCase(row)" class="edit-change-badge badge-added">新增</span>
              <button class="remove-case-btn" @click="removeCase(idx)" title="移除此用例">
                <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 2l8 8M10 2l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
              </button>
            </div>

          </template>
        </div>
      </div>

      <div v-if="!readonly" class="edit-panel edit-panel-picker">
        <div class="edit-panel-header">
          <span class="edit-panel-title">
            用例库
            <span v-if="pickerAddedCount > 0" class="edit-panel-count count-accent">+{{ pickerAddedCount }}</span>
          </span>
          <div class="edit-panel-actions">
            <UiSelect v-model="pickerDomain" @change="onPickerFilterChange" placeholder="领域" clearable size="small" class="picker-select-sm" :options="domains.map(d => ({ label: d, value: d }))" />
            <UiSelect v-model="pickerApp" @change="onPickerFilterChange" placeholder="应用" clearable size="small" class="picker-select-sm" :options="apps.map(a => ({ label: a, value: a }))" />
          </div>
        </div>
        <div v-if="removedCases.length > 0" class="edit-removed-section">
          <div class="edit-removed-header">
            <span class="edit-removed-title">已移除 ({{ removedCases.length }})</span>
          </div>
          <div class="edit-removed-list">
            <div
              v-for="(row, idx) in removedCases"
              :key="'rem-' + idx"
              class="edit-picker-item case-removed-item"
            >
              <div class="edit-case-info">
                <div class="edit-case-main">
                  <span class="edit-case-content removed-text">{{ row.original_content }}</span>
                </div>
                <div class="edit-case-meta">
                  <UiTag v-if="row.app_name" size="small">{{ row.app_name }}</UiTag>
                  <span class="domain-label">{{ row.domain }}</span>
                </div>
              </div>
              <button class="restore-case-btn" @click="restoreCase(idx)" title="恢复此用例">
                <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M1 4.5A5 5 0 0 1 9.7 3M11 7.5A5 5 0 0 1 2.3 9" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/><path d="M9.7 1v2H7.7M2.3 11V9h2" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </button>
            </div>
          </div>
        </div>
        <div v-if="pickerLoading" class="edit-picker-loading">
          <div class="loading-spinner"></div>
          <span>加载用例...</span>
        </div>
        <div v-else-if="pickerFilteredCases.length === 0 && removedCases.length === 0" class="edit-case-empty">
          <span>{{ pickerAllCases.length === 0 ? '暂无可用用例' : '所有用例已添加' }}</span>
        </div>
        <div v-else-if="pickerFilteredCases.length > 0" class="edit-picker-list">
          <div
            v-for="row in pickerFilteredCases"
            :key="`${row._source}_${row._index}`"
            class="edit-picker-item"
            @click="togglePickerRow(row)"
          >
            <UiCheckbox :model-value="isPickerRowSelected(row)" @click.stop @change="togglePickerRow(row)" />
            <div class="edit-case-info">
              <div class="edit-case-main">
                <span class="edit-case-content">{{ row.original_content }}</span>
              </div>
              <div class="edit-case-meta">
                <UiTag size="small">{{ row.app_name }}</UiTag>
                <span class="domain-label">{{ row.domain }}</span>
                <span v-if="row.test_steps" class="edit-case-steps">{{ row.test_steps }}</span>
              </div>
            </div>
          </div>
        </div>
        <div v-if="pickerFilteredCases.length > 0" class="edit-picker-footer">
          <span class="muted" style="font-size:12px">{{ pickerFilteredCases.length }} 个可用</span>
          <UiButton size="small" text @click="addAllFiltered">全部添加</UiButton>
        </div>
      </div>
    </div>

    <div v-if="!readonly && hasChanges" class="edit-change-summary">
      <div class="summary-chips">
        <span v-if="addedCount > 0" class="summary-chip chip-added">+{{ addedCount }} 新增</span>
        <span v-if="removedCount > 0" class="summary-chip chip-removed">-{{ removedCount }} 移除</span>
        <span class="summary-chip chip-total">{{ cases.length }} 最终用例</span>
      </div>
    </div>

    <template #footer>
      <template v-if="readonly">
        <UiButton @click="visible = false" title="关闭对话框">关闭</UiButton>
      </template>
      <template v-else>
        <UiButton @click="visible = false" title="取消并关闭对话框">取消</UiButton>
        <UiButton type="primary" :loading="submitting" :disabled="!hasChanges" @click="handleSubmit" title="保存修改">
          {{ submitting ? '保存中...' : hasChanges ? `保存修改 (${addedCount + removedCount} 项变更)` : '无变更' }}
        </UiButton>
      </template>
    </template>
  </UiModal>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { UiButton, UiInput, UiSelect, UiCheckbox, UiTag, UiModal, Toast } from '@/ui'
import { getPlanResource, updatePlanResource, listCases, listDomains, listApps } from '@/api'
import type { PlanResource, CaseItem, TestCaseItem } from '@/types'

const props = defineProps<{
  modelValue: boolean
  resource: PlanResource | null
  readonly?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'updated': []
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
})

const originalFilename = ref('')
const category = ref('')
const cases = ref<TestCaseItem[]>([])
const originalCases = ref<TestCaseItem[]>([])
const caseSearch = ref('')
const pickerDomain = ref('')
const pickerApp = ref('')
const pickerAllCases = ref<CaseItem[]>([])
const pickerLoading = ref(false)
const dragIndex = ref<number | null>(null)
const dragOverIndex = ref<number | null>(null)
const showOriginalContent = ref(false)
const submitting = ref(false)
const domains = ref<string[]>([])
const apps = ref<string[]>([])

function getCaseKey(c: TestCaseItem): string {
  return `${c.app_name}||${c.original_content}||${c.test_steps}`
}

const originalKeys = computed(() => new Set(originalCases.value.map(c => getCaseKey(c))))

function isNewCase(c: TestCaseItem): boolean {
  return !originalKeys.value.has(getCaseKey(c))
}

const currentCases = computed(() => {
  return [...cases.value].sort((a, b) => {
    const aNew = isNewCase(a) ? 0 : 1
    const bNew = isNewCase(b) ? 0 : 1
    return aNew - bNew
  })
})

const removedCases = computed(() => {
  const currentKeys = new Set(cases.value.map(c => getCaseKey(c)))
  return originalCases.value.filter(c => !currentKeys.has(getCaseKey(c)))
})

const addedCount = computed(() =>
  cases.value.filter(c => !originalKeys.value.has(getCaseKey(c))).length
)

const removedCount = computed(() => removedCases.value.length)

const hasChanges = computed(() =>
  addedCount.value > 0 || removedCount.value > 0 ||
  category.value !== originalFilename.value.replace('.json', '')
)

const pickerAddedCount = computed(() => {
  const currentKeys = new Set(cases.value.map(c => getCaseKey(c)))
  return pickerAllCases.value.filter(c => currentKeys.has(`${c.app_name}||${c.original_content}||${c.test_steps}`)).length
})

const pickerFilteredCases = computed(() => {
  const currentKeys = new Set(cases.value.map(c => getCaseKey(c)))
  return pickerAllCases.value.filter(c => {
    if (pickerDomain.value && c.domain !== pickerDomain.value) return false
    if (pickerApp.value && c.app_name !== pickerApp.value) return false
    const key = `${c.app_name}||${c.original_content}||${c.test_steps}`
    if (currentKeys.has(key)) return false
    return true
  })
})

const filteredCurrentCases = computed(() => {
  if (!caseSearch.value) return currentCases.value
  const q = caseSearch.value.toLowerCase()
  return currentCases.value.filter(c =>
    c.original_content.toLowerCase().includes(q) ||
    (c.test_steps && c.test_steps.toLowerCase().includes(q)) ||
    (c.app_name && c.app_name.toLowerCase().includes(q)) ||
    (c.domain && c.domain.toLowerCase().includes(q))
  )
})

const filteredReadonlyCases = computed(() => {
  if (!caseSearch.value) return cases.value
  const q = caseSearch.value.toLowerCase()
  return cases.value.filter(c =>
    c.original_content.toLowerCase().includes(q) ||
    (c.test_steps && c.test_steps.toLowerCase().includes(q)) ||
    (c.app_name && c.app_name.toLowerCase().includes(q)) ||
    (c.domain && c.domain.toLowerCase().includes(q))
  )
})

const CARD_COLORS = ['#4f6ef7', '#e85d04', '#2da44e', '#9333ea', '#d4a72c', '#0891b2', '#dc2626', '#7c3aed']

function hashStr(s: string): number {
  let h = 0
  for (let i = 0; i < s.length; i++) h = s.charCodeAt(i) + ((h << 5) - h)
  return Math.abs(h)
}

function getCardColor(s: string): string {
  return CARD_COLORS[hashStr(s) % CARD_COLORS.length]
}

watch(visible, async (v) => {
  if (v && props.resource) {
    try {
      const detail = await getPlanResource(props.resource.filename)
      originalFilename.value = props.resource.filename
      category.value = detail.category
      cases.value = [...detail.cases]
      originalCases.value = [...detail.cases]
      caseSearch.value = ''
      if (!props.readonly) {
        pickerLoading.value = true
        try {
          pickerAllCases.value = await listCases()
          if (domains.value.length === 0) domains.value = await listDomains()
          if (apps.value.length === 0) apps.value = await listApps()
        } catch (err) {
          console.error('加载用例失败:', err)
          Toast.error('加载用例失败')
        } finally {
          pickerLoading.value = false
        }
      }
    } catch (err) {
      console.error('获取详情失败:', err)
      Toast.error('获取详情失败')
    }
  }
})

function handleClose() {
  originalFilename.value = ''
  category.value = ''
  cases.value = []
  originalCases.value = []
  caseSearch.value = ''
}

function onDragStart(e: DragEvent, idx: number) {
  dragIndex.value = idx
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(idx))
  }
}

function onDragOver(idx: number) {
  dragOverIndex.value = idx
}

function onDragDrop(e: DragEvent, dropIdx: number) {
  e.preventDefault()
  const fromIdx = dragIndex.value
  if (fromIdx === null || fromIdx === dropIdx) return
  const filtered = filteredCurrentCases.value
  if (fromIdx >= filtered.length || dropIdx >= filtered.length) return
  const fromCase = filtered[fromIdx]
  const toCase = filtered[dropIdx]
  const realFrom = cases.value.indexOf(fromCase)
  const realTo = cases.value.indexOf(toCase)
  if (realFrom === -1 || realTo === -1) return
  const [item] = cases.value.splice(realFrom, 1)
  cases.value.splice(realTo, 0, item)
  dragIndex.value = null
  dragOverIndex.value = null
}

function togglePickerRow(c: CaseItem) {
  const idx = cases.value.findIndex(
    (ec: TestCaseItem) => ec.test_steps === c.test_steps && ec.app_name === c.app_name
  )
  if (idx >= 0) {
    cases.value.splice(idx, 1)
  } else {
    const newCase: TestCaseItem = {
      app_name: c.app_name, bundle_name: c.bundle_name,
      original_content: c.original_content, test_steps: c.test_steps, domain: c.domain,
    }
    cases.value.push(newCase)
  }
}

function isPickerRowSelected(c: CaseItem): boolean {
  return cases.value.some(
    (ec: TestCaseItem) => ec.test_steps === c.test_steps && ec.app_name === c.app_name
  )
}

function addAllFiltered() {
  const newCases = pickerFilteredCases.value.map(c => ({
    app_name: c.app_name, bundle_name: c.bundle_name,
    original_content: c.original_content, test_steps: c.test_steps, domain: c.domain,
  }))
  cases.value.push(...newCases)
}

function onPickerFilterChange() {}

function removeCase(idx: number) {
  const caseItem = filteredCurrentCases.value[idx]
  if (!caseItem) return
  const realIdx = cases.value.indexOf(caseItem)
  if (realIdx !== -1) cases.value.splice(realIdx, 1)
}

function restoreCase(idx: number) {
  const restored = removedCases.value[idx]
  if (!restored) return

  const originalIdx = originalCases.value.indexOf(restored)
  if (originalIdx === -1) {
    cases.value.push({ ...restored })
    return
  }

  let insertIdx = cases.value.length
  for (let i = 0; i < cases.value.length; i++) {
    const caseOrigIdx = originalCases.value.indexOf(cases.value[i])
    if (caseOrigIdx > originalIdx) {
      insertIdx = i
      break
    }
  }

  cases.value.splice(insertIdx, 0, { ...restored })
}

async function handleSubmit() {
  if (submitting.value) return
  submitting.value = true
  try {
    const newCategory = category.value || originalFilename.value.replace('.json', '')
    await updatePlanResource(originalFilename.value, {
      category: newCategory,
      cases: cases.value,
    })
    Toast.success('用例集更新成功')
    visible.value = false
    emit('updated')
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '更新失败')
  } finally {
    submitting.value = false
  }
}
</script>

<style>
.ui-modal.edit-plan-dialog {
  max-height: 70vh;
  height: 70vh;
}
.ui-modal.edit-plan-dialog .ui-modal-body {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
</style>

<style scoped>
.edit-category-inline {
  display: flex;
  align-items: center;
}
.toggle-original-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  background: var(--card-bg);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
  white-space: nowrap;
}
.toggle-original-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-soft);
}
.toggle-original-btn.active {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-soft);
}
.edit-panels {
  display: flex;
  gap: 16px;
  margin-bottom: 16px;
  flex: 1;
  min-height: 0;
  overflow: visible;
}
.edit-panels-single {
  display: flex;
  flex-direction: column;
}
.edit-panel {
  flex: 1;
  background: var(--hover-bg);
  border-radius: 10px;
  padding: 14px;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}
.edit-panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  flex-shrink: 0;
  min-height: 44px;
}
.edit-panel-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  display: flex;
  align-items: center;
  gap: 8px;
}
.edit-panel-count {
  font-size: 12px;
  font-weight: 500;
  color: var(--text-muted);
  background: var(--card-bg);
  padding: 2px 8px;
  border-radius: 10px;
}
.edit-panel-count.count-accent {
  background: var(--accent-soft);
  color: var(--accent);
}
.edit-panel-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
  margin-left: 12px;
}
.edit-search-mini {
  position: relative;
  display: flex;
  align-items: center;
  flex: 1;
  min-width: 0;
}
.edit-search-mini svg {
  position: absolute;
  left: 8px;
  color: var(--text-muted);
  pointer-events: none;
}
.edit-search-input-mini {
  flex: 1;
  min-width: 0;
  height: 32px;
  padding: 0 8px 0 26px;
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  background: var(--card-bg);
  color: var(--text-primary);
  font-size: 12px;
  outline: none;
}
.edit-search-input-mini:focus {
  border-color: var(--accent);
}
.picker-select-sm {
  width: 100px;
}
.edit-case-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.edit-case-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100px;
  color: var(--text-muted);
  font-size: 13px;
}
.edit-case-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  background: var(--card-bg);
  border-radius: 6px;
  border: 1px solid var(--border-subtle);
}
.edit-case-item.drag-over {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.edit-case-item.case-removed {
  opacity: 0.6;
}
.edit-case-drag {
  cursor: grab;
  color: var(--text-muted);
  display: flex;
  align-items: center;
}
.edit-case-idx {
  font-size: 11px;
  color: var(--text-muted);
  min-width: 20px;
}
.edit-case-idx.removed-idx {
  text-decoration: line-through;
}
.edit-case-info {
  flex: 1;
  min-width: 0;
}
.edit-case-main {
  display: flex;
  align-items: center;
}
.edit-case-content {
  font-size: 13px;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.edit-case-content.removed-text {
  text-decoration: line-through;
  color: var(--text-muted);
}
.edit-case-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 2px;
}
.domain-label {
  font-size: 11px;
  color: var(--text-secondary);
}
.edit-case-steps {
  font-size: 11px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 150px;
}
.edit-change-badge {
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 4px;
  font-weight: 500;
}
.badge-added {
  background: rgba(45, 164, 78, 0.1);
  color: var(--success);
}
.badge-removed {
  background: rgba(220, 38, 38, 0.1);
  color: var(--danger);
}
.remove-case-btn,
.restore-case-btn {
  width: 24px;
  height: 24px;
  border: none;
  background: transparent;
  border-radius: 4px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  transition: all 0.15s;
}
.remove-case-btn:hover {
  background: rgba(220, 38, 38, 0.1);
  color: var(--danger);
}
.restore-case-btn:hover {
  background: rgba(45, 164, 78, 0.1);
  color: var(--success);
}
.edit-picker-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  height: 100px;
  color: var(--text-muted);
  font-size: 13px;
}
.loading-spinner {
  width: 20px;
  height: 20px;
  border: 2px solid var(--border-subtle);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
.edit-picker-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.edit-removed-section {
  margin-bottom: 12px;
  flex-shrink: 0;
}
.edit-removed-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--border-subtle);
}
.edit-removed-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--danger);
}
.edit-removed-list {
  max-height: 150px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.case-removed-item {
  opacity: 0.7;
  cursor: default;
}
.case-removed-item:hover {
  border-color: var(--border-subtle);
  background: var(--card-bg);
}
.edit-picker-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  background: var(--card-bg);
  border-radius: 6px;
  border: 1px solid var(--border-subtle);
  cursor: pointer;
  transition: all 0.15s;
}
.edit-picker-item:hover {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.edit-picker-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--border-subtle);
  flex-shrink: 0;
}
.edit-change-summary {
  display: flex;
  justify-content: center;
  margin-bottom: 8px;
  flex-shrink: 0;
}
.summary-chips {
  display: flex;
  gap: 8px;
}
.summary-chip {
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 12px;
  font-weight: 500;
}
.chip-added {
  background: rgba(45, 164, 78, 0.1);
  color: var(--success);
}
.chip-removed {
  background: rgba(220, 38, 38, 0.1);
  color: var(--danger);
}
.chip-total {
  background: var(--hover-bg);
  color: var(--text-primary);
}

.readonly-case-list {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.readonly-case-card {
  background: var(--card-bg);
  border-radius: 10px;
  padding: 14px 16px;
  border: 1px solid var(--border-subtle);
}
.ro-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}
.ro-card-app-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.ro-card-avatar {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 14px;
  flex-shrink: 0;
}
.ro-card-app-info {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.ro-card-app-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}
.ro-card-bundle {
  font-size: 11px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ro-domain-badge {
  font-size: 11px;
  font-weight: 500;
  padding: 2px 8px;
  border-radius: 10px;
  border: 1px solid;
  flex-shrink: 0;
}
.ro-card-body {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.ro-card-section {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.ro-card-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
}
.ro-card-content {
  font-size: 13px;
  color: var(--text-primary);
  line-height: 1.5;
  margin: 0;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.ro-card-steps {
  color: var(--text-secondary);
  -webkit-line-clamp: 3;
}
</style>
