<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { getExecutionIntents, startTestExecution } from '../api'
import type { IntentsSummary } from '../types'
import { ElMessage } from 'element-plus/es/components/message/index'

const { t, locale } = useI18n()
const props = defineProps<{ modelValue: boolean; taskId: string }>()
const emit = defineEmits<{ (e: 'update:modelValue', val: boolean): void }>()

const loading = ref(false)
const errorMsg = ref('')
const summary = ref<IntentsSummary | null>(null)
const selectedIds = ref<Set<string>>(new Set())
const expandedDomains = ref<Set<string>>(new Set())
const useOpenAiExample = ref(false)
const openAiModel = ref('gpt-5.5')
const openAiApiKey = ref('')
const enableResultReview = ref(true)

const allIds = computed(() => {
  if (!summary.value) return []
  const ids: string[] = []
  for (const d of summary.value.domains) {
    for (const i of d.independent) ids.push(i.id)
    for (const i of d.dependent) ids.push(i.id)
  }
  return ids
})

const selectedCount = computed(() => selectedIds.value.size)
const totalCount = computed(() => allIds.value.length)
const allSelected = computed(() => selectedCount.value === totalCount.value && totalCount.value > 0)

async function loadIntents() {
  if (!props.taskId) return
  loading.value = true
  errorMsg.value = ''
  summary.value = null
  selectedIds.value = new Set()
  try {
    const res = await getExecutionIntents(props.taskId, locale.value)
    summary.value = res.data
    for (const d of res.data.domains) {
      expandedDomains.value.add(d.domain)
      for (const i of d.independent) selectedIds.value.add(i.id)
      for (const i of d.dependent) selectedIds.value.add(i.id)
    }
  } catch (e: any) {
    if (e.response?.status === 404) {
      errorMsg.value = t('testExecution.intentsNotFound')
    } else {
      errorMsg.value = t('testExecution.loadFailed')
    }
  } finally {
    loading.value = false
  }
}

watch(() => props.modelValue, async (visible) => {
  if (visible && props.taskId) {
    await loadIntents()
  }
})

// Reload intents when locale changes while the dialog is visible
watch(locale, async () => {
  if (props.modelValue && props.taskId) {
    await loadIntents()
  }
})

function toggleSelectAll() {
  if (allSelected.value) {
    selectedIds.value = new Set()
  } else {
    selectedIds.value = new Set(allIds.value)
  }
}

function toggleDomain(domain: string) {
  if (expandedDomains.value.has(domain)) {
    expandedDomains.value.delete(domain)
  } else {
    expandedDomains.value.add(domain)
  }
}

function toggleDomainSelection(domain: string) {
  if (!summary.value) return
  const d = summary.value.domains.find(g => g.domain === domain)
  if (!d) return
  const domainIds = [...d.independent.map(i => i.id), ...d.dependent.map(i => i.id)]
  const allSel = domainIds.every(id => selectedIds.value.has(id))
  const newSet = new Set(selectedIds.value)
  if (allSel) {
    domainIds.forEach(id => newSet.delete(id))
  } else {
    domainIds.forEach(id => newSet.add(id))
  }
  selectedIds.value = newSet
}

function isDomainAllSelected(domain: string): boolean {
  if (!summary.value) return false
  const d = summary.value.domains.find(g => g.domain === domain)
  if (!d) return false
  const domainIds = [...d.independent.map(i => i.id), ...d.dependent.map(i => i.id)]
  return domainIds.length > 0 && domainIds.every(id => selectedIds.value.has(id))
}

function toggleIntent(id: string) {
  const newSet = new Set(selectedIds.value)
  if (newSet.has(id)) newSet.delete(id)
  else newSet.add(id)
  selectedIds.value = newSet
}

async function handleStart() {
  if (selectedIds.value.size === 0) {
    ElMessage.warning(t('testExecution.noSelection'))
    return
  }
  const modelOverride = useOpenAiExample.value
    ? {
        name: openAiModel.value.trim() || 'gpt-5.5',
        base_url: 'https://api.openai.com/v1',
        api_key: openAiApiKey.value.trim(),
        provider: 'openai',
        temperature: 0.1,
        top_p: 0.9,
        frequency_penalty: 0.5,
      }
    : undefined
  if (useOpenAiExample.value && !modelOverride?.api_key) {
    ElMessage.warning(t('testExecution.openAiApiKeyRequired'))
    return
  }
  try {
    await startTestExecution(props.taskId, Array.from(selectedIds.value), modelOverride, locale.value, enableResultReview.value)
    emit('update:modelValue', false)
  } catch (e: any) {
    errorMsg.value = e.response?.data?.detail || t('testExecution.startFailed')
  }
}

function isBlockedItem(itemId: string, domainGroup: any): boolean {
  return domainGroup.blocked.some((item: any) => item.id === itemId)
}

function getDomainColor(domain: string): string {
  const colors: Record<string, string> = {
    '查询中心': '#4f6eff',
    '聚焦': '#06b6d4',
    '课程表': '#8b5cf6',
    '选项': '#f97316',
    '设置': '#f97316',
  }
  for (const [key, color] of Object.entries(colors)) {
    if (domain.includes(key)) return color
  }
  return '#6b7285'
}
</script>

<template>
  <ElDialog
    :model-value="modelValue"
    @update:model-value="emit('update:modelValue', $event)"
    :title="t('testExecution.title')"
    width="80%"
    top="5vh"
    :close-on-click-modal="false"
    class="test-execution-dialog"
  >
    <div v-if="loading" class="flex items-center justify-center py-12">
      <div class="loading-spinner"></div>
      <span class="ml-3 text-[var(--text-muted)]">{{ t('common.loading') }}</span>
    </div>

    <div v-else-if="errorMsg" class="empty-state">
      <div class="empty-icon">🚀</div>
      <p class="text-[var(--text-secondary)]">{{ errorMsg }}</p>
    </div>

    <div v-else-if="summary" class="select-phase">
      <div class="selection-toolbar">
        <div class="tool-left">
          <span class="tool-title">{{ t('testExecution.selectIntents') }}</span>
          <span class="tool-count">{{ selectedCount }} / {{ totalCount }}</span>
        </div>
        <button class="select-all-btn" @click="toggleSelectAll">
          {{ allSelected ? t('testExecution.deselectAll') : t('testExecution.selectAll') }}
        </button>
      </div>

      <div class="model-override">
        <label class="model-toggle">
          <input v-model="enableResultReview" type="checkbox" />
          <span>{{ t('testExecution.enableResultReview') }}</span>
        </label>
        <label class="model-toggle">
          <input v-model="useOpenAiExample" type="checkbox" />
          <span>{{ t('testExecution.openAiMultimodalExample') }}</span>
        </label>
        <div v-if="useOpenAiExample" class="model-fields">
          <input
            v-model="openAiModel"
            class="model-input model-name"
            placeholder="gpt-5.5"
            autocomplete="off"
          />
          <input
            v-model="openAiApiKey"
            class="model-input model-key"
            type="password"
            placeholder="OpenAI API Key"
            autocomplete="off"
          />
        </div>
      </div>

      <div class="domains-list">
        <div v-for="domainGroup in summary.domains" :key="domainGroup.domain" class="domain-card">
          <div class="domain-header" @click="toggleDomain(domainGroup.domain)">
            <div class="domain-left">
              <input
                type="checkbox"
                :checked="isDomainAllSelected(domainGroup.domain)"
                @click.stop="toggleDomainSelection(domainGroup.domain)"
                class="domain-checkbox"
              />
              <span
                class="domain-name"
                :style="{ color: getDomainColor(domainGroup.domain) }"
              >{{ domainGroup.domain }}</span>
              <span class="domain-count">
                {{ domainGroup.independent.length + domainGroup.dependent.length }} {{ t('testExecution.intents') }}
                <span v-if="domainGroup.blocked.length > 0" class="blocked-count">
                  (+{{ domainGroup.blocked.length }} {{ t('testExecution.blocked') }})
                </span>
              </span>
            </div>
            <span class="expand-icon">{{ expandedDomains.has(domainGroup.domain) ? '▾' : '▸' }}</span>
          </div>

          <div v-if="expandedDomains.has(domainGroup.domain)" class="domain-items">
            <div
              v-for="item in [...domainGroup.independent, ...domainGroup.dependent, ...domainGroup.blocked]"
              :key="item.id"
              :class="['intent-row', { 'intent-blocked': isBlockedItem(item.id, domainGroup) }]"
              @click="!isBlockedItem(item.id, domainGroup) && toggleIntent(item.id)"
            >
              <input
                type="checkbox"
                :checked="selectedIds.has(item.id)"
                :disabled="isBlockedItem(item.id, domainGroup)"
                class="intent-checkbox"
                @click.stop
                @change.stop="toggleIntent(item.id)"
              />
              <span class="intent-id">{{ item.id }}</span>
              <span class="intent-desc">{{ item.steps_preview || item.description || item.feature_path }}</span>
              <span v-if="item.depends_on_setup && item.depends_on_setup.length > 0" class="dep-badge">
                {{ t('testExecution.hasSetup') }}
              </span>
              <span v-if="isBlockedItem(item.id, domainGroup)" class="blocked-badge">
                {{ item.reason || 'blocked' }}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div class="action-bar">
        <button
          class="start-btn"
          :disabled="selectedCount === 0"
          @click="handleStart"
        >
          {{ t('testExecution.startExecution') }} ({{ selectedCount }})
        </button>
      </div>
    </div>
  </ElDialog>
</template>

<style scoped>
.test-execution-dialog :deep(.el-dialog__body) {
  max-height: 70vh;
  overflow-y: auto;
  padding: 16px 20px;
}

.loading-spinner {
  width: 24px;
  height: 24px;
  border: 2px solid var(--border-subtle);
  border-top-color: var(--accent-blue);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 48px 0;
}

.empty-icon {
  font-size: 48px;
  margin-bottom: 12px;
  opacity: 0.5;
}

.selection-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  padding: 8px 12px;
  background: var(--bg-page);
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
}

.tool-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.tool-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}

.tool-count {
  font-size: 12px;
  font-family: 'JetBrains Mono', monospace;
  color: var(--accent-blue);
  background: rgba(79, 110, 255, 0.08);
  padding: 1px 8px;
  border-radius: 3px;
}

.select-all-btn {
  font-size: 12px;
  color: var(--accent-blue);
  background: none;
  border: 1px solid rgba(79, 110, 255, 0.3);
  border-radius: 4px;
  padding: 3px 10px;
  cursor: pointer;
  transition: all 0.15s;
}

.select-all-btn:hover {
  background: rgba(79, 110, 255, 0.06);
  border-color: var(--accent-blue);
}

.model-override {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  padding: 8px 12px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
}

.model-toggle {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-width: 150px;
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.model-fields {
  display: grid;
  grid-template-columns: minmax(120px, 180px) minmax(180px, 1fr);
  gap: 8px;
  min-width: 0;
}

.model-input {
  width: 100%;
  min-width: 0;
  height: 30px;
  padding: 0 9px;
  border: 1px solid var(--border-subtle);
  border-radius: 4px;
  background: var(--bg-page);
  color: var(--text-primary);
  font-size: 12px;
  outline: none;
}

.model-input:focus {
  border-color: var(--accent-blue);
}

.domains-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 50vh;
  overflow-y: auto;
  padding: 2px;
}

.domain-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
}

.domain-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  cursor: pointer;
  transition: background 0.15s;
  background: var(--bg-card);
  position: relative;
  z-index: 1;
}

.domain-header:hover {
  background: rgba(79, 110, 255, 0.04);
}

.domain-left {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  min-width: 0;
}

.domain-checkbox,
.intent-checkbox {
  accent-color: var(--accent-blue);
  cursor: pointer;
}

.domain-name {
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
}

.domain-count {
  font-size: 11px;
  color: var(--text-muted);
  white-space: nowrap;
}

.blocked-count {
  color: #ef4444;
  opacity: 0.7;
}

.expand-icon {
  font-size: 12px;
  color: var(--text-muted);
  flex-shrink: 0;
  margin-left: 8px;
}

.domain-items {
  border-top: 1px solid var(--border-subtle);
  padding: 6px 0;
  background: var(--bg-page);
}

.intent-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 14px 6px 32px;
  cursor: pointer;
  transition: background 0.1s;
  font-size: 12px;
  position: relative;
}

.intent-row:hover {
  background: rgba(79, 110, 255, 0.02);
}

.intent-id {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  font-weight: 600;
  color: #4f6eff;
  background: rgba(79, 110, 255, 0.08);
  padding: 1px 6px;
  border-radius: 3px;
  white-space: nowrap;
}

.intent-desc {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-secondary);
}

.dep-badge {
  font-size: 10px;
  color: #06b6d4;
  background: rgba(6, 182, 212, 0.08);
  padding: 1px 6px;
  border-radius: 3px;
  white-space: nowrap;
}

.intent-blocked {
  opacity: 0.5;
  cursor: not-allowed;
}

.intent-blocked:hover {
  background: transparent;
}

.intent-blocked .intent-checkbox {
  cursor: not-allowed;
}

.intent-blocked .intent-id {
  color: var(--text-muted);
  background: var(--bg-page);
}

.blocked-badge {
  font-size: 10px;
  color: #ef4444;
  background: rgba(239, 68, 68, 0.08);
  padding: 1px 6px;
  border-radius: 3px;
  white-space: nowrap;
  text-transform: capitalize;
}

.action-bar {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px solid var(--border-subtle);
}

.start-btn {
  background: var(--accent-blue);
  color: #fff;
  border: none;
  border-radius: var(--radius-sm);
  padding: 8px 24px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}

.start-btn:hover:not(:disabled) {
  opacity: 0.9;
  transform: translateY(-1px);
}

.start-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
</style>
