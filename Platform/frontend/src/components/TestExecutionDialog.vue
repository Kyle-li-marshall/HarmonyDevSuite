<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import { useI18n } from 'vue-i18n'
import { getExecutionIntents, startTestExecution, getTestExecutionStatus, cancelTestExecution, getTestExecutionStdout } from '../api'
import type { IntentsSummary, TestExecutionStatus, TestExecutionProgress } from '../types'
import { ElDialog, ElMessage } from 'element-plus'
import { usePipelineStream } from '../composables/usePipelineStream'

const { t } = useI18n()
const props = defineProps<{ modelValue: boolean; taskId: string }>()
const emit = defineEmits<{ (e: 'update:modelValue', val: boolean): void }>()

const taskIdRef = computed(() => props.taskId)
const { testExecutionProgress: wsProgress, testExecutionCompleted: wsCompleted, testExecutionLines: wsLines, connected: wsConnected } = usePipelineStream(taskIdRef)

const loading = ref(false)
const errorMsg = ref('')
const summary = ref<IntentsSummary | null>(null)
const selectedIds = ref<Set<string>>(new Set())
const expandedDomains = ref<Set<string>>(new Set())
const phase = ref<'select' | 'running' | 'completed' | 'failed'>('select')
const execStatus = ref<TestExecutionStatus | null>(null)
const execLines = ref<string[]>([])
const pollTimer = ref<ReturnType<typeof setInterval> | null>(null)
const logContentRef = ref<HTMLElement | null>(null)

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

const progressPercent = computed(() => {
  if (!execStatus.value || execStatus.value.total_cases === 0) return 0
  const p = execStatus.value.progress
  return Math.round(((p.executed) / execStatus.value.total_cases) * 100)
})

watch(wsProgress, (progress) => {
  if (progress && phase.value === 'running' && execStatus.value) {
    execStatus.value.progress = progress
  }
})

watch(wsCompleted, (completed) => {
  if (completed && phase.value === 'running') {
    phase.value = 'completed'
    stopPolling()
    getTestExecutionStdout(props.taskId).then(res => {
      execLines.value = res.data.lines
    }).catch(() => {})
  }
})

watch(wsLines, () => {
  nextTick(() => {
    if (logContentRef.value) {
      logContentRef.value.scrollTop = logContentRef.value.scrollHeight
    }
  })
}, { deep: true })

watch(() => props.modelValue, async (visible) => {
  if (visible && props.taskId) {
    loading.value = true
    errorMsg.value = ''
    summary.value = null
    phase.value = 'select'
    execStatus.value = null
    execLines.value = []
    selectedIds.value = new Set()
    try {
      const res = await getExecutionIntents(props.taskId)
      summary.value = res.data
      for (const d of res.data.domains) {
        expandedDomains.value.add(d.domain)
        for (const i of d.independent) selectedIds.value.add(i.id)
        for (const i of d.dependent) selectedIds.value.add(i.id)
      }
      try {
        const statusRes = await getTestExecutionStatus(props.taskId)
        if (statusRes.data.status === 'running') {
          phase.value = 'running'
          execStatus.value = statusRes.data
          startPolling()
        } else if (statusRes.data.status === 'completed') {
          phase.value = 'completed'
          execStatus.value = statusRes.data
        } else if (statusRes.data.status === 'failed') {
          phase.value = 'failed'
          execStatus.value = statusRes.data
        }
      } catch (statusErr: any) {
        if (statusErr.response?.status !== 404) {
          throw statusErr
        }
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
  } else {
    stopPolling()
  }
})

function toggleSelectAll() {
  if (allSelected.value) {
    selectedIds.value = new Set()
  } else {
    selectedIds.value = new Set(allIds.value)
  }
}

function resetToSelect() {
  phase.value = 'select'
  execStatus.value = null
  execLines.value = []
  stopPolling()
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
  try {
    phase.value = 'running'
    const res = await startTestExecution(props.taskId, Array.from(selectedIds.value))
    execStatus.value = {
      task_id: props.taskId,
      status: 'running',
      total_cases: res.data.total_cases,
      progress: { executed: 0, pass: 0, fail: 0, unknown: 0 },
      started_at: new Date().toISOString(),
      ended_at: null,
      summary: null,
      reports_dir: null,
    }
    startPolling()
  } catch (e: any) {
    phase.value = 'failed'
    errorMsg.value = e.response?.data?.detail || t('testExecution.startFailed')
  }
}

async function handleCancel() {
  try {
    await cancelTestExecution(props.taskId)
    stopPolling()
    phase.value = 'failed'
  } catch (e) {
    console.error(e)
  }
}

function startPolling() {
  stopPolling()
  pollTimer.value = setInterval(async () => {
    try {
      const res = await getTestExecutionStatus(props.taskId)
      execStatus.value = res.data
      if (res.data.status === 'completed') {
        phase.value = 'completed'
        stopPolling()
        const stdoutRes = await getTestExecutionStdout(props.taskId)
        execLines.value = stdoutRes.data.lines
      } else if (res.data.status === 'failed') {
        phase.value = 'failed'
        stopPolling()
        const stdoutRes = await getTestExecutionStdout(props.taskId)
        execLines.value = stdoutRes.data.lines
      }
    } catch (e) {
      console.error(e)
    }
  }, 2000)
}

function stopPolling() {
  if (pollTimer.value) {
    clearInterval(pollTimer.value)
    pollTimer.value = null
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

    <div v-else-if="errorMsg && phase === 'select'" class="empty-state">
      <div class="empty-icon">🚀</div>
      <p class="text-[var(--text-secondary)]">{{ errorMsg }}</p>
    </div>

    <div v-else-if="phase === 'select' && summary" class="select-phase">
      <div class="selection-toolbar">
        <div class="tool-left">
          <span class="tool-title">{{ t('testExecution.selectIntents') }}</span>
          <span class="tool-count">{{ selectedCount }} / {{ totalCount }}</span>
        </div>
        <button class="select-all-btn" @click="toggleSelectAll">
          {{ allSelected ? t('testExecution.deselectAll') : t('testExecution.selectAll') }}
        </button>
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
                  (+{{ domainGroup.blocked.length }} blocked)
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

    <div v-else-if="phase === 'running'" class="running-phase">
      <div class="exec-status-card">
        <div class="exec-header">
          <span class="exec-icon pulse">🚀</span>
          <span class="exec-title">{{ t('testExecution.executing') }}</span>
          <span class="exec-count">{{ execStatus?.progress.executed || 0 }} / {{ execStatus?.total_cases || 0 }}</span>
        </div>
        <div class="progress-bar-wrap">
          <div class="progress-bar" :style="{ width: progressPercent + '%' }"></div>
        </div>
        <div class="progress-stats">
          <span class="stat-pass">✓ {{ execStatus?.progress.pass || 0 }}</span>
          <span class="stat-fail">✗ {{ execStatus?.progress.fail || 0 }}</span>
          <span class="stat-unknown">? {{ execStatus?.progress.unknown || 0 }}</span>
        </div>
      </div>
      <div v-if="wsLines.length > 0" class="exec-log">
        <div class="log-header">{{ t('testExecution.executionLog') }}</div>
        <div class="log-content" ref="logContentRef">
          <div v-for="(line, idx) in wsLines" :key="idx" class="log-line">{{ line }}</div>
        </div>
      </div>
      <div class="exec-actions">
        <button class="cancel-btn" @click="handleCancel">{{ t('common.cancel') }}</button>
      </div>
    </div>

    <div v-else-if="phase === 'completed'" class="completed-phase">
      <div class="exec-status-card completed">
        <div class="exec-header">
          <span class="exec-icon">✅</span>
          <span class="exec-title">{{ t('testExecution.executionCompleted') }}</span>
        </div>
        <div class="final-stats">
          <div class="final-stat stat-pass">
            <span class="final-num">{{ execStatus?.progress.pass || 0 }}</span>
            <span class="final-label">{{ t('testExecution.passed') }}</span>
          </div>
          <div class="final-stat stat-fail">
            <span class="final-num">{{ execStatus?.progress.fail || 0 }}</span>
            <span class="final-label">{{ t('testExecution.failed') }}</span>
          </div>
          <div class="final-stat stat-unknown">
            <span class="final-num">{{ execStatus?.progress.unknown || 0 }}</span>
            <span class="final-label">{{ t('testExecution.unknown') }}</span>
          </div>
        </div>
        <div class="progress-bar-wrap">
          <div class="progress-bar progress-complete" :style="{ width: '100%' }"></div>
        </div>
      </div>
      <div v-if="execLines.length > 0" class="exec-log">
        <div class="log-header">{{ t('testExecution.executionLog') }}</div>
        <div class="log-content">
          <div v-for="(line, idx) in execLines.slice(-50)" :key="idx" class="log-line">{{ line }}</div>
        </div>
      </div>
      <div class="exec-actions">
        <button class="retry-btn" @click="resetToSelect">{{ t('testExecution.executeAgain') }}</button>
      </div>
    </div>

    <div v-else-if="phase === 'failed'" class="failed-phase">
      <div class="exec-status-card failed">
        <div class="exec-header">
          <span class="exec-icon">❌</span>
          <span class="exec-title">{{ t('testExecution.executionFailed') }}</span>
        </div>
        <div v-if="execStatus" class="final-stats">
          <div class="final-stat stat-pass">
            <span class="final-num">{{ execStatus.progress.pass }}</span>
            <span class="final-label">{{ t('testExecution.passed') }}</span>
          </div>
          <div class="final-stat stat-fail">
            <span class="final-num">{{ execStatus.progress.fail }}</span>
            <span class="final-label">{{ t('testExecution.failed') }}</span>
          </div>
        </div>
      </div>
      <div v-if="execLines.length > 0" class="exec-log">
        <div class="log-header">{{ t('testExecution.executionLog') }}</div>
        <div class="log-content">
          <div v-for="(line, idx) in execLines.slice(-50)" :key="idx" class="log-line log-error">{{ line }}</div>
        </div>
      </div>
      <div class="exec-actions">
        <button class="retry-btn" @click="resetToSelect">{{ t('testExecution.executeAgain') }}</button>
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

.exec-status-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 16px;
}

.exec-status-card.completed {
  border-color: rgba(52, 199, 89, 0.3);
}

.exec-status-card.failed {
  border-color: rgba(239, 68, 68, 0.3);
}

.exec-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.exec-icon {
  font-size: 20px;
}

.exec-icon.pulse {
  animation: pulse 1.5s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.exec-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}

.exec-count {
  margin-left: auto;
  font-family: 'JetBrains Mono', monospace;
  font-size: 14px;
  font-weight: 700;
  color: var(--accent-blue);
}

.progress-bar-wrap {
  height: 6px;
  background: var(--bg-page);
  border-radius: 3px;
  overflow: hidden;
  margin-bottom: 8px;
}

.progress-bar {
  height: 100%;
  background: var(--accent-blue);
  border-radius: 3px;
  transition: width 0.3s ease;
}

.progress-complete {
  background: var(--accent-green);
}

.progress-stats {
  display: flex;
  gap: 16px;
  font-size: 13px;
  font-weight: 600;
}

.stat-pass { color: var(--accent-green); }
.stat-fail { color: var(--accent-red); }
.stat-unknown { color: var(--text-muted); }

.final-stats {
  display: flex;
  gap: 24px;
  margin-bottom: 12px;
}

.final-stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}

.final-num {
  font-size: 24px;
  font-weight: 700;
}

.final-label {
  font-size: 11px;
  color: var(--text-muted);
}

.exec-actions {
  display: flex;
  justify-content: center;
  margin-top: 16px;
  gap: 12px;
}

.cancel-btn {
  background: rgba(239, 68, 68, 0.1);
  color: var(--accent-red);
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: var(--radius-sm);
  padding: 6px 20px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}

.cancel-btn:hover {
  background: rgba(239, 68, 68, 0.2);
}

.retry-btn {
  background: var(--accent-blue);
  color: #fff;
  border: none;
  border-radius: var(--radius-sm);
  padding: 6px 20px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}

.retry-btn:hover {
  opacity: 0.9;
}

.exec-log {
  margin-top: 16px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  overflow: hidden;
}

.log-header {
  padding: 6px 12px;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  background: var(--bg-page);
  border-bottom: 1px solid var(--border-subtle);
}

.log-content {
  max-height: 400px;
  overflow-y: auto;
  padding: 8px 12px;
  background: #1e1e2e;
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  line-height: 1.6;
}

.log-line {
  color: rgba(255, 255, 255, 0.7);
  white-space: pre-wrap;
  word-break: break-all;
}

.log-error {
  color: rgba(239, 68, 68, 0.9);
}
</style>
