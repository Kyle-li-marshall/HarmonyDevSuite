<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { getTestIntents } from '../api'
import { ElDialog, ElTabs, ElTabPane, ElMessage } from 'element-plus'

const { t, locale } = useI18n()
const props = defineProps<{ modelValue: boolean; taskId: string }>()
const emit = defineEmits<{ (e: 'update:modelValue', val: boolean): void }>()

const loading = ref(false)
const errorMsg = ref('')
const data = ref<any>(null)
const activeTab = ref('independent')
const searchQuery = ref('')
const expandedItems = ref<Set<string>>(new Set())

function normalizeSteps(value: any): string {
  if (Array.isArray(value)) return value.map(String).join('，')
  return value ? String(value) : ''
}

function normalizeList(value: any): string[] {
  if (Array.isArray(value)) return value.map(String).filter(Boolean)
  return value ? [String(value)] : []
}

function normalizeIntent(item: any) {
  return {
    ...item,
    id: item.id || item.test_id || item.testId || item.case_id || item.caseId || '',
    title: item.title || item.name || '',
    feature_path: item.feature_path || item.featurePath || '',
    source_file: item.source_file || item.sourceFile || '',
    raw_identifier: item.raw_identifier || item.rawIdentifier || '',
    expected_results: normalizeList(item.expected_results || item.expectedResults || item.expected_result || item.expectedResult),
    depends_on_setup: normalizeList(item.depends_on_setup || item.dependsOnSetup),
    preconditions: normalizeList(item.preconditions || item.preConditions || item.precondition),
    setup_type: item.setup_type || item.setupType || '',
    steps: normalizeSteps(item.steps),
  }
}

function normalizeIntentData(raw: any) {
  const independent = (raw.independent_intents || raw.independentIntents || raw.test_intents || raw.testIntents || raw.intents || []).map(normalizeIntent)
  const setup = (raw.setup_intents || raw.setupIntents || []).map(normalizeIntent)
  const dependent = (raw.dependent_intents || raw.dependentIntents || []).map(normalizeIntent)
  const blocked = (raw.blocked_intents || raw.blockedIntents || []).map(normalizeIntent)
  const statistics = raw.statistics || {
    independent: independent.length,
    setup: setup.length,
    dependent: dependent.length,
    blocked: blocked.length,
    total: independent.length + setup.length + dependent.length + blocked.length,
    function_points: new Set([...independent, ...setup, ...dependent, ...blocked].map((i: any) => i.feature_path).filter(Boolean)).size,
  }
  return {
    ...raw,
    statistics,
    independent_intents: independent,
    setup_intents: setup,
    dependent_intents: dependent,
    blocked_intents: blocked,
  }
}

const stats = computed(() => {
  const s = data.value?.statistics || { independent: 0, setup: 0, dependent: 0, blocked: 0, total: 0, function_points: 0 }
  if (!s.function_points && data.value) {
    const allIntents = [
      ...(data.value.independent_intents || []),
      ...(data.value.setup_intents || []),
      ...(data.value.dependent_intents || []),
      ...(data.value.blocked_intents || []),
    ]
    const uniquePaths = new Set(allIntents.map((i: any) => i.feature_path).filter(Boolean))
    s.function_points = uniquePaths.size
  }
  return s
})

const filteredIntents = computed(() => {
  const q = searchQuery.value.toLowerCase()
  if (!q) return currentIntents.value
  return currentIntents.value.filter((item: any) =>
    (item.id || '').toLowerCase().includes(q) ||
    (item.steps || '').toLowerCase().includes(q) ||
    (item.feature_path || '').toLowerCase().includes(q) ||
    (item.domain || '').toLowerCase().includes(q)
  )
})

const currentIntents = computed(() => {
  if (!data.value) return []
  switch (activeTab.value) {
    case 'independent': return data.value.independent_intents || []
    case 'setup': return data.value.setup_intents || []
    case 'dependent': return data.value.dependent_intents || []
    case 'blocked': return data.value.blocked_intents || []
    default: return []
  }
})

watch(() => props.modelValue, async (visible) => {
  if (visible && props.taskId) {
    loading.value = true
    errorMsg.value = ''
    data.value = null
    try {
      const res = await getTestIntents(props.taskId, locale.value)
      data.value = normalizeIntentData(res.data)
    } catch (e: any) {
      if (e.response?.status === 404) {
        errorMsg.value = t('testIntents.notGenerated')
      } else {
        errorMsg.value = t('testIntents.loadFailed')
      }
    } finally {
      loading.value = false
    }
  }
})

watch(locale, async () => {
  if (props.modelValue && props.taskId) {
    loading.value = true
    errorMsg.value = ''
    data.value = null
    try {
      const res = await getTestIntents(props.taskId, locale.value)
      data.value = normalizeIntentData(res.data)
    } catch (e: any) {
      errorMsg.value = e.response?.status === 404 ? t('testIntents.notGenerated') : t('testIntents.loadFailed')
    } finally {
      loading.value = false
    }
  }
})

function toggleExpand(id: string) {
  if (expandedItems.value.has(id)) {
    expandedItems.value.delete(id)
  } else {
    expandedItems.value.add(id)
  }
}

function getTabLabel(tab: string): string {
  switch (tab) {
    case 'independent': return `${t('testIntents.independent')} (${stats.value.independent})`
    case 'setup': return `${t('testIntents.setup')} (${stats.value.setup})`
    case 'dependent': return `${t('testIntents.dependent')} (${stats.value.dependent})`
    case 'blocked': return `${t('testIntents.blocked')} (${stats.value.blocked})`
    default: return tab
  }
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

function getIntentTypeColor(id: string): { bg: string; text: string } {
  if (id.startsWith('INT')) return { bg: 'rgba(79,110,255,0.08)', text: '#4f6eff' }
  if (id.startsWith('SET')) return { bg: 'rgba(6,182,212,0.08)', text: '#06b6d4' }
  if (id.startsWith('BLK')) return { bg: 'rgba(239,68,68,0.08)', text: '#ef4444' }
  return { bg: 'rgba(160,166,180,0.08)', text: '#6b7285' }
}
</script>

<template>
  <ElDialog
    :model-value="modelValue"
    @update:model-value="emit('update:modelValue', $event)"
    :title="t('pipelineRun.testCases')"
    width="80%"
    top="5vh"
    :close-on-click-modal="true"
    class="test-intents-dialog"
  >
    <div v-if="loading" class="flex items-center justify-center py-12">
      <div class="loading-spinner"></div>
      <span class="ml-3 text-[var(--text-muted)]">{{ t('common.loading') }}</span>
    </div>

    <div v-else-if="errorMsg" class="empty-state">
      <div class="empty-icon">🎯</div>
      <p class="text-[var(--text-secondary)]">{{ errorMsg }}</p>
    </div>

    <div v-else-if="data" class="intents-content">
      <div class="stats-bar">
        <div class="stats-grid">
          <div class="stat-card stat-total">
            <div class="stat-number">{{ stats.total }}</div>
            <div class="stat-label">{{ t('testIntents.totalIntents') }}</div>
          </div>
          <div class="stat-card stat-independent">
            <div class="stat-number">{{ stats.independent }}</div>
            <div class="stat-label">{{ t('testIntents.independent') }}</div>
          </div>
          <div class="stat-card stat-setup">
            <div class="stat-number">{{ stats.setup }}</div>
            <div class="stat-label">{{ t('testIntents.setup') }}</div>
          </div>
          <div class="stat-card stat-dependent">
            <div class="stat-number">{{ stats.dependent }}</div>
            <div class="stat-label">{{ t('testIntents.dependent') }}</div>
          </div>
          <div class="stat-card stat-blocked">
            <div class="stat-number">{{ stats.blocked }}</div>
            <div class="stat-label">{{ t('testIntents.blocked') }}</div>
          </div>
          <div class="stat-card stat-fp">
            <div class="stat-number">{{ stats.function_points }}</div>
            <div class="stat-label">{{ t('testIntents.functionPoints') }}</div>
          </div>
        </div>
      </div>

      <div class="search-bar">
        <input
          v-model="searchQuery"
          type="text"
          :placeholder="t('testIntents.searchPlaceholder')"
          class="search-input"
        />
      </div>

      <ElTabs v-model="activeTab" class="intent-tabs">
        <ElTabPane name="independent" :label="getTabLabel('independent')" />
        <ElTabPane name="setup" :label="getTabLabel('setup')" />
        <ElTabPane name="dependent" :label="getTabLabel('dependent')" />
        <ElTabPane name="blocked" :label="getTabLabel('blocked')" />
      </ElTabs>

      <div class="intents-list">
        <div v-if="filteredIntents.length === 0" class="no-results">
          {{ t('testIntents.noMatches') }}
        </div>
        <div
          v-for="item in filteredIntents"
          :key="item.id"
          class="intent-card"
          @click="toggleExpand(item.id)"
        >
          <div class="intent-header">
            <span
              class="intent-id-badge"
              :style="{ backgroundColor: getIntentTypeColor(item.id).bg, color: getIntentTypeColor(item.id).text }"
            >
              {{ item.id }}
            </span>
            <span
              v-if="item.domain"
              class="domain-badge"
              :style="{ backgroundColor: getDomainColor(item.domain) + '15', color: getDomainColor(item.domain) }"
            >
              {{ item.domain }}
            </span>
            <span v-if="item.feature_path" class="feature-path">{{ item.feature_path }}</span>
            <span v-else-if="item.title" class="feature-path">{{ item.title }}</span>
            <span v-if="item.destructive" class="destructive-badge">{{ t('testIntents.destructive') }}</span>
            <span class="expand-icon">{{ expandedItems.has(item.id) ? '▾' : '▸' }}</span>
          </div>

          <div v-if="expandedItems.has(item.id)" class="intent-detail">
            <div v-if="item.steps" class="detail-section">
              <div class="detail-label">{{ t('testIntents.steps') }}</div>
              <div class="detail-content steps-content">{{ item.steps }}</div>
            </div>

            <div v-if="item.description" class="detail-section">
              <div class="detail-label">{{ t('testIntents.description') }}</div>
              <div class="detail-content">{{ item.description }}</div>
            </div>

            <div v-if="item.preconditions?.length" class="detail-section">
              <div class="detail-label">{{ t('testIntents.preconditions') }}</div>
              <div class="detail-content steps-content">{{ item.preconditions.join('，') }}</div>
            </div>

            <div v-if="item.expected_results.length" class="detail-section">
              <div class="detail-label">{{ t('testIntents.expectedResults') }}</div>
              <div class="detail-content steps-content">{{ item.expected_results.join('，') }}</div>
            </div>

            <div v-if="item.reason" class="detail-section">
              <div class="detail-label">{{ t('testIntents.blockReason') }}</div>
              <div class="detail-content reason-content">{{ item.reason }}</div>
            </div>

            <div v-if="item.depends_on_setup.length" class="detail-section">
              <div class="detail-label">{{ t('testIntents.dependsOnSetup') }}</div>
              <div class="detail-meta">
                <span v-for="dep in item.depends_on_setup" :key="dep" class="dep-tag">{{ dep }}</span>
              </div>
            </div>

            <div v-if="item.setup_type" class="detail-section">
              <div class="detail-label">{{ t('testIntents.setupType') }}</div>
              <span class="setup-type-badge">{{ item.setup_type }}</span>
            </div>

            <div class="detail-section detail-source">
              <div v-if="item.source_file" class="source-info">
                <span class="detail-label">{{ t('testIntents.sourceFile') }}</span>
                <span class="font-mono text-[11px] text-[var(--text-muted)]">{{ item.source_file }}</span>
              </div>
              <div v-if="item.raw_identifier" class="source-info">
                <span class="detail-label">{{ t('testIntents.identifier') }}</span>
                <span class="font-mono text-[11px] text-[var(--text-muted)]">{{ item.raw_identifier }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </ElDialog>
</template>

<style scoped>
.test-intents-dialog :deep(.el-dialog__body) {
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

.stats-bar {
  margin-bottom: 16px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 8px;
}

.stat-card {
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  text-align: center;
}

.stat-number {
  font-size: 20px;
  font-weight: 700;
  line-height: 1.2;
}

.stat-label {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}

.stat-total { background: rgba(79,110,255,0.06); }
.stat-total .stat-number { color: var(--accent-blue); }
.stat-independent { background: rgba(79,110,255,0.06); }
.stat-independent .stat-number { color: #4f6eff; }
.stat-setup { background: rgba(6,182,212,0.06); }
.stat-setup .stat-number { color: #06b6d4; }
.stat-dependent { background: rgba(139,92,246,0.06); }
.stat-dependent .stat-number { color: #8b5cf6; }
.stat-blocked { background: rgba(239,68,68,0.06); }
.stat-blocked .stat-number { color: #ef4444; }
.stat-fp { background: rgba(52,199,89,0.06); }
.stat-fp .stat-number { color: #34c759; }

.search-bar {
  margin-bottom: 12px;
}

.search-input {
  width: 100%;
  padding: 8px 14px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  font-size: 13px;
  color: var(--text-primary);
  background: var(--bg-page);
  outline: none;
  transition: border-color 0.2s;
}

.search-input:focus {
  border-color: var(--accent-blue);
}

.search-input::placeholder {
  color: var(--text-muted);
}

.intent-tabs :deep(.el-tabs__nav) {
  border-bottom: 1px solid var(--border-subtle);
}

.intent-tabs :deep(.el-tabs__item) {
  font-size: 13px;
  font-weight: 500;
}

.intent-tabs :deep(.el-tabs__active-bar) {
  background-color: var(--accent-blue);
}

.intents-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 50vh;
  overflow-y: auto;
}

.no-results {
  text-align: center;
  padding: 32px 0;
  color: var(--text-muted);
  font-size: 13px;
}

.intent-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all 0.15s;
}

.intent-card:hover {
  border-color: rgba(79, 110, 255, 0.2);
  background: rgba(79, 110, 255, 0.02);
}

.intent-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  min-height: 36px;
}

.intent-id-badge {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 3px;
  white-space: nowrap;
}

.domain-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 3px;
  white-space: nowrap;
}

.feature-path {
  font-size: 12px;
  color: var(--text-secondary);
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.destructive-badge {
  font-size: 10px;
  font-weight: 600;
  color: var(--accent-red);
  background: rgba(239, 68, 68, 0.08);
  padding: 1px 6px;
  border-radius: 3px;
}

.expand-icon {
  font-size: 12px;
  color: var(--text-muted);
  margin-left: auto;
}

.intent-detail {
  padding: 8px 12px 12px;
  border-top: 1px solid var(--border-subtle);
  animation: fadeIn 0.2s ease-out;
}

@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

.detail-section {
  margin-bottom: 8px;
}

.detail-section:last-child {
  margin-bottom: 0;
}

.detail-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.detail-content {
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.6;
}

.steps-content {
  background: var(--bg-page);
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
}

.reason-content {
  background: rgba(239, 68, 68, 0.04);
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  border: 1px solid rgba(239, 68, 68, 0.1);
  color: #b91c1c;
}

.detail-meta {
  display: flex;
  gap: 6px;
}

.dep-tag {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  font-weight: 600;
  color: #06b6d4;
  background: rgba(6, 182, 212, 0.08);
  padding: 1px 8px;
  border-radius: 3px;
}

.setup-type-badge {
  font-size: 11px;
  font-weight: 500;
  color: #06b6d4;
  background: rgba(6, 182, 212, 0.08);
  padding: 2px 10px;
  border-radius: 3px;
}

.detail-source {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
}

.source-info {
  display: flex;
  align-items: center;
  gap: 6px;
}
</style>
