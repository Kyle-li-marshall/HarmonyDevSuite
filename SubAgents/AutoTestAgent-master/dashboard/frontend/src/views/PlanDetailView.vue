<template>
  <div class="plan-detail-page">
    <div class="page-header">
      <div class="header-left">
        <UiButton @click="goBack" text class="back-btn">
          <IconArrowLeft :size="16" />
        </UiButton>
        <div class="header-title-area">
          <h1 class="page-title">{{ plan?.category || '执行计划' }}</h1>
          <div class="header-meta">
            <UiTag v-if="executionStatus" :type="statusType(executionStatus.total_runs > 0 ? 'completed' : 'pending')" size="small" effect="dark">{{ statusText(executionStatus.total_runs > 0 ? 'completed' : 'pending') }}</UiTag>
            <span v-if="plan" class="header-id">ID: {{ plan.plan_id }}</span>
          </div>
        </div>
      </div>
      <div class="header-right">
        <UiButton v-if="selectedCaseData" size="small" @click="caseLogPanelOpen = !caseLogPanelOpen">
          <IconDocument :size="16" />
          日志
        </UiButton>
        <UiButton type="danger" size="small" text @click="handleDelete">删除计划</UiButton>
      </div>
    </div>

    <template v-if="plan">
      <div class="top-bar">
        <div class="stats-strip">
          <div class="strip-item">
            <span class="strip-val">{{ executionStatus?.total_runs || 0 }}</span>
            <span class="strip-lbl">总执行</span>
          </div>
          <div class="strip-sep"></div>
          <div class="strip-item">
            <span class="strip-val">{{ (executionStatus?.pass_count || 0) + (executionStatus?.fail_count || 0) }}</span>
            <span class="strip-lbl">已完成</span>
          </div>
          <div class="strip-sep"></div>
          <div class="strip-item strip-pass">
            <span class="strip-val">{{ executionStatus?.pass_count || 0 }}</span>
            <span class="strip-lbl">通过</span>
          </div>
          <div class="strip-sep"></div>
          <div class="strip-item strip-fail">
            <span class="strip-val">{{ executionStatus?.fail_count || 0 }}</span>
            <span class="strip-lbl">失败</span>
          </div>
        </div>
        <div v-if="executionStatus && executionStatus.total_runs > 0" class="progress-inline">
          <div class="progress-info">
            <span class="progress-label">执行进度</span>
            <span class="progress-value">{{ progressPercent }}%</span>
          </div>
          <UiProgress :percentage="progressPercent" :stroke-width="6" class="progress-bar" />
        </div>
      </div>

      <div class="main-layout">
        <div class="case-sidebar">
          <div class="sidebar-head">
            <span class="sidebar-title">用例列表</span>
            <div class="sidebar-stats">
              <span class="sb-dot sb-dot-pass">{{ passCount }}</span>
              <span class="sb-dot sb-dot-fail">{{ failCount }}</span>
              <span class="sb-dot sb-dot-pending">{{ pendingCount }}</span>
            </div>
          </div>
          <div class="sidebar-follow-bar">
            <button
              :class="['auto-follow-toggle', { active: autoFollowCase }]"
              @click="autoFollowCase = !autoFollowCase"
              :title="autoFollowCase ? '自动跟随中 - 点击关闭' : '自动跟随已关闭 - 点击开启'"
            >
              <span v-if="autoFollowCase" class="follow-dot"></span>
              {{ autoFollowCase ? '自动跟随' : '跟随关闭' }}
            </button>
          </div>
          <div v-if="cases.length > 0" class="case-list">
            <div
              v-for="c in cases"
              :key="c.exec_index"
              :class="['case-item', { 'case-selected': selectedCase === c.exec_index }]"
              @click="selectCase(c.exec_index)"
            >
              <span :class="['status-dot-sm', `dot-${c.status.toLowerCase()}`]"></span>
              <span class="case-index">#{{ c.exec_index }}</span>
              <span v-if="c.test_steps" class="case-steps">{{ c.test_steps }}</span>
              <span class="case-duration">{{ c.duration_seconds ? c.duration_seconds + 's' : '' }}</span>
              <span v-if="c.annotation" :class="['ann-icon', c.annotation.human_result === 'PASS' ? 'ann-pass' : 'ann-fail']" :title="`人工: ${c.annotation.human_result}`">
                <IconCheck v-if="c.annotation.human_result === 'PASS'" :size="14" />
                <IconCircleClose v-else :size="14" />
              </span>
            </div>
          </div>
          <div v-else class="cases-empty">
            <IconLoading v-if="isRunning" :size="24" class="icon-spin" />
            <p>{{ isRunning ? '用例加载中...' : '暂无用例数据' }}</p>
          </div>
        </div>

        <div class="execution-panel">
          <div v-if="selectedCaseData" class="execution-content">
            <div class="execution-top">
              <div class="execution-title-group">
                <span class="execution-title">用例 #{{ selectedCaseData.exec_index }}</span>
                <UiTag :type="caseStatusType(selectedCaseData.status)" size="small">{{ selectedCaseData.status }}</UiTag>
                <span v-if="selectedCaseData.duration_seconds" class="execution-duration">{{ selectedCaseData.duration_seconds }}s</span>
              </div>
              <span v-if="selectedCaseData.test_steps" class="execution-desc">{{ selectedCaseData.test_steps }}</span>
            </div>

            <div v-if="selectedCaseData.reason" class="execution-reason">
              <span class="reason-dot" :class="selectedCaseData.status === 'PASS' ? 'dot-pass' : 'dot-fail'"></span>
              <span :class="['reason-text', selectedCaseData.status === 'PASS' ? 'text-success' : 'text-danger']">{{ selectedCaseData.reason }}</span>
            </div>

            <CaseExecutionDetail
              :report-data="caseReportData"
              :log-content="caseLog"
              :status="selectedCaseData.status"
              :result="selectedCaseData.reason"
              v-model:show-log-panel="caseLogPanelOpen"
            />

            <div v-if="selectedCaseData.uuid" class="annotation-section">
              <CaseAnnotationPanel
                :case-uuid="selectedCaseData.uuid"
                :annotation="selectedCaseData.annotation"
                :last-run-status="selectedCaseData.status"
                @saved="onAnnotationSaved"
              />
            </div>
          </div>

          <div v-else class="execution-placeholder">
            <div class="placeholder-icon">
              <IconList :size="28" />
            </div>
            <p class="placeholder-text">选择左侧用例查看执行详情</p>
          </div>
        </div>
      </div>
    </template>

    <div v-else-if="loading" class="loading-state">
      <IconLoading :size="32" class="icon-spin" />
      <p>加载中...</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { UiButton, UiTag, UiProgress, IconArrowLeft, IconLoading, IconDocument, IconList, IconCheck, IconCircleClose, Toast, confirm } from '@/ui'
import { getBatchPlan, getBatchPlanCases, getBatchPlanCaseLog, getBatchPlanCaseReportData, deleteBatchPlan, getPlanExecutionStatus } from '@/api'
import type { BatchPlan, BatchCaseResult, ReportData, CaseAnnotation } from '@/types'
import CaseExecutionDetail from '@/components/CaseExecutionDetail.vue'
import CaseAnnotationPanel from '@/components/CaseAnnotation.vue'

const props = defineProps<{ id: string }>()
const router = useRouter()
const plan = ref<BatchPlan | null>(null)
const executionStatus = ref<any>(null)
const cases = ref<BatchCaseResult[]>([])
const selectedCase = ref<number>(0)
const caseLog = ref('')
const caseReportData = ref<ReportData | null>(null)
const caseLogPanelOpen = ref(false)
const loading = ref(true)
const autoFollowCase = ref(true)
let pollTimer: ReturnType<typeof setInterval> | null = null
let lastCaseCompleteSteps = 0
let lastSelectedCaseStatus: string | null = null

function countCompleteSteps(data: ReportData | null): number {
  if (!data?.events) return 0
  const stepsWithToolEnd = new Set<number>()
  for (const ev of data.events) {
    if (ev.event_type === 'mcp_tool_end' && ev.step_number != null && ev.step_number > 0) {
      stepsWithToolEnd.add(ev.step_number)
    }
  }
  return stepsWithToolEnd.size
}

const selectedCaseData = computed(() => cases.value.find(c => c.exec_index === selectedCase.value))
const isRunning = computed(() => {
  if (!executionStatus.value) return false
  // 如果有执行数据且还有未完成的用例，认为正在运行
  const totalRuns = executionStatus.value.total_runs || 0
  const passCount = executionStatus.value.pass_count || 0
  const failCount = executionStatus.value.fail_count || 0
  return totalRuns > 0 && (passCount + failCount) < totalRuns
})

const progressPercent = computed(() => {
  if (!executionStatus.value || !executionStatus.value.total_runs) return 0
  const completed = (executionStatus.value.pass_count || 0) + (executionStatus.value.fail_count || 0)
  return Math.round(completed / executionStatus.value.total_runs * 100)
})

const passCount = computed(() => cases.value.filter(c => c.status === 'PASS').length)
const failCount = computed(() => cases.value.filter(c => c.status === 'FAIL').length)
const pendingCount = computed(() => cases.value.length - passCount.value - failCount.value)

function statusText(status: string): string {
  const map: Record<string, string> = { pending: '等待执行', running: '正在执行', completed: '执行完成', cancelled: '用户取消', failed: '执行失败' }
  return map[status] || status
}

function statusType(status: string): string {
  const map: Record<string, string> = { pending: 'warning', running: 'primary', completed: 'success', failed: 'danger' }
  return map[status] || 'info'
}

function caseStatusType(status: string): string {
  const map: Record<string, string> = { PASS: 'success', FAIL: 'danger', UNKNOWN: 'warning', pending: 'warning', running: 'primary' }
  return map[status] || 'info'
}

function formatTime(iso: string): string {
  try { return new Date(iso).toLocaleString('zh-CN') } catch { return iso }
}

async function fetchPlan() {
  try {
    plan.value = await getBatchPlan(props.id)
    // 获取执行状态
    try {
      executionStatus.value = await getPlanExecutionStatus(props.id)
    } catch {
      executionStatus.value = null
    }
    // 如果有执行状态且还在运行中，继续轮询
    if (executionStatus.value && isRunning.value) {
      startPolling()
    } else {
      stopPolling()
    }
  } catch (err) { console.error('获取计划失败:', err) }
  finally { loading.value = false }
}

async function fetchCases() {
  try {
    const result = await getBatchPlanCases(props.id)

    const prevSelectedStatus = lastSelectedCaseStatus
    const prevSelectedIndex = selectedCase.value

    cases.value = result

    if (result.length > 0 && selectedCase.value === 0) {
      selectedCase.value = result[0].exec_index
      fetchCaseData()
    }

    const currentCase = result.find(c => c.exec_index === prevSelectedIndex)
    const currentStatus = currentCase?.status || null
    lastSelectedCaseStatus = currentStatus

    if (
      autoFollowCase.value &&
      prevSelectedStatus === 'running' &&
      currentStatus && ['PASS', 'FAIL', 'UNKNOWN'].includes(currentStatus)
    ) {
      const nextRunning = result.find(c => c.status === 'running' && c.exec_index !== prevSelectedIndex)
      if (nextRunning) {
        selectedCase.value = nextRunning.exec_index
        caseLogPanelOpen.value = false
        lastCaseCompleteSteps = 0
        lastSelectedCaseStatus = null
        fetchCaseData()
      }
    }
  } catch { cases.value = [] }
}

async function fetchCaseData() {
  if (!selectedCase.value) { caseLog.value = ''; caseReportData.value = null; return }
  await Promise.all([fetchCaseLog(), fetchCaseReportData()])
}

async function fetchCaseLog() {
  if (!selectedCase.value) { caseLog.value = ''; return }
  try { caseLog.value = await getBatchPlanCaseLog(props.id, selectedCase.value) }
  catch { caseLog.value = '' }
}

async function fetchCaseReportData() {
  if (!selectedCase.value) { caseReportData.value = null; return }
  try {
    caseReportData.value = await getBatchPlanCaseReportData(props.id, selectedCase.value)
    lastCaseCompleteSteps = countCompleteSteps(caseReportData.value)
  }
  catch { caseReportData.value = null }
}

async function fetchCaseReportDataSmart() {
  if (!selectedCase.value) return
  try {
    const newData = await getBatchPlanCaseReportData(props.id, selectedCase.value)
    const newCount = countCompleteSteps(newData)
    const isDone = !isRunning.value
    if (newCount > lastCaseCompleteSteps || isDone) {
      caseReportData.value = newData
      lastCaseCompleteSteps = newCount
    }
  } catch { }
}

function selectCase(index: number) {
  selectedCase.value = index
  caseLogPanelOpen.value = false
  lastCaseCompleteSteps = 0
  lastSelectedCaseStatus = null
  autoFollowCase.value = false
  fetchCaseData()
}

const isMounted = ref(true)

function startPolling() {
  if (!pollTimer) pollTimer = setInterval(async () => {
    if (!isMounted.value) return
    await fetchPlan()
    if (!isMounted.value) return
    await fetchCases()
    if (!isMounted.value) return
    if (selectedCase.value > 0) {
      await fetchCaseLog()
      if (!isMounted.value) return
      await fetchCaseReportDataSmart()
    }
  }, 3000)
}
function stopPolling() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null } }

async function handleDelete() {
  try { await confirm('确定要删除此计划吗？', '此操作不可撤销。') } catch { return }
  try {
    await deleteBatchPlan(props.id)
    Toast.success('计划已删除')
    router.push({ name: 'plans' })
  } catch (err) {
    console.error('删除失败:', err)
    Toast.error('删除计划失败')
  }
}

function onAnnotationSaved(annotation: CaseAnnotation) {
  const caseItem = cases.value.find(c => c.exec_index === selectedCase.value)
  if (caseItem) {
    caseItem.annotation = annotation
  }
}

function goBack() { router.push({ name: 'plans' }) }

onMounted(() => { fetchPlan(); fetchCases() })
onUnmounted(() => {
  isMounted.value = false
  stopPolling()
})
</script>

<style scoped>
.plan-detail-page {
  padding: 24px 28px;
  min-height: 100%;
  display: flex;
  flex-direction: column;
  gap: 16px;
  animation: fadeInPage 0.25s ease;
}
@keyframes fadeInPage {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
}
.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}
.back-btn {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
}
.back-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.header-title-area {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.page-title {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.3px;
  line-height: 1.2;
}
.header-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}
.header-id {
  font-size: 12px;
  color: var(--text-muted);
  font-family: var(--font-mono, monospace);
}
.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.top-bar {
  display: flex;
  align-items: center;
  gap: 20px;
  padding: 14px 18px;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  flex-shrink: 0;
}
.stats-strip {
  display: flex;
  align-items: center;
  gap: 16px;
  flex: 1;
}
.strip-item {
  display: flex;
  align-items: baseline;
  gap: 5px;
}
.strip-val {
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary);
}
.strip-lbl {
  font-size: 13px;
  color: var(--text-muted);
  font-weight: 500;
}
.strip-pass .strip-val { color: var(--success); }
.strip-fail .strip-val { color: var(--danger); }
.strip-sep {
  width: 1px;
  height: 24px;
  background: var(--border-subtle);
}
.progress-inline {
  flex-shrink: 0;
  min-width: 200px;
  max-width: 280px;
}
.progress-info {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}
.progress-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
}
.progress-value {
  font-size: 14px;
  font-weight: 700;
  color: var(--accent);
}

.main-layout {
  display: flex;
  gap: 16px;
  flex: 1;
  min-height: 0;
}

.case-sidebar {
  width: 260px;
  flex-shrink: 0;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.sidebar-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg);
  flex-shrink: 0;
}
.sidebar-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-primary);
}
.sidebar-stats {
  display: flex;
  gap: 6px;
}
.sb-dot {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 10px;
  line-height: 1.6;
}
.sb-dot-pass { background: rgba(45, 164, 78, 0.1); color: var(--success); }
.sb-dot-fail { background: rgba(207, 34, 46, 0.1); color: var(--danger); }
.sb-dot-pending { background: rgba(210, 168, 44, 0.1); color: var(--warning); }

.case-list {
  flex: 1;
  overflow-y: auto;
  padding: 4px 0;
}
.case-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  cursor: pointer;
  transition: all 0.12s;
  border-bottom: 1px solid color-mix(in srgb, var(--border-subtle) 40%, transparent);
}
.case-item:last-child { border-bottom: none; }
.case-item:hover { background: var(--hover-bg); }
.case-selected {
  background: var(--accent-soft);
  border-right: 2px solid var(--accent);
}
.case-selected:hover { background: var(--accent-soft); }

.status-dot-sm {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}
.dot-pass { background: var(--success); }
.dot-fail { background: var(--danger); }
.dot-unknown { background: var(--text-muted); }
.dot-pending { background: var(--warning); }
.dot-running { background: var(--accent); box-shadow: 0 0 4px var(--accent); }

.case-index {
  font-size: 12px;
  color: var(--text-muted);
  min-width: 28px;
  font-weight: 600;
  font-family: var(--font-mono, monospace);
}
.case-steps {
  flex: 1;
  font-size: 13px;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  line-height: 1.3;
}
.case-duration {
  font-size: 11px;
  color: var(--text-muted);
  font-family: var(--font-mono, monospace);
  flex-shrink: 0;
}
.ann-icon {
  flex-shrink: 0;
  display: flex;
  align-items: center;
}
.ann-icon.ann-pass { color: var(--success); }
.ann-icon.ann-fail { color: var(--danger); }

.cases-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 20px;
  color: var(--text-muted);
  gap: 8px;
}
.cases-empty .icon-spin { font-size: 24px; }
.cases-empty p { font-size: 14px; }

.execution-panel {
  flex: 1;
  min-width: 0;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.execution-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.execution-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 20px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg);
  flex-shrink: 0;
  gap: 12px;
}
.execution-title-group {
  display: flex;
  align-items: center;
  gap: 8px;
}
.execution-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
}
.execution-duration {
  font-size: 12px;
  color: var(--text-muted);
  background: var(--card-bg);
  padding: 2px 8px;
  border-radius: 6px;
  border: 1px solid var(--border-subtle);
  font-family: var(--font-mono, monospace);
}
.execution-desc {
  font-size: 13px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 360px;
  flex-shrink: 1;
}

.execution-reason {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 20px;
  border-bottom: 1px solid var(--border-subtle);
  background: color-mix(in srgb, var(--card-bg) 97%, var(--bg));
  flex-shrink: 0;
}
.reason-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
}
.reason-text {
  font-size: 13px;
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.text-success { color: var(--success); }
.text-danger { color: var(--danger); }

.annotation-section {
  padding: 0 20px 16px;
  flex-shrink: 0;
}

.execution-placeholder {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: var(--text-muted);
}
.placeholder-icon {
  width: 56px;
  height: 56px;
  border-radius: 14px;
  background: var(--accent-soft);
  color: var(--accent);
  display: flex;
  align-items: center;
  justify-content: center;
}
.placeholder-text {
  font-size: 14px;
}

.loading-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 80px 32px;
  color: var(--text-muted);
  gap: 12px;
}
.loading-state .icon-spin { font-size: 32px; }
.loading-state p { font-size: 15px; }

.sidebar-follow-bar {
  padding: 6px 12px;
  border-bottom: 1px solid var(--border-subtle);
}
.auto-follow-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 12px;
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}
.auto-follow-toggle.active {
  border-color: var(--accent);
  color: var(--accent);
  background: rgba(59, 130, 246, 0.06);
}
.follow-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
  animation: follow-pulse 1.5s ease-in-out infinite;
}
@keyframes follow-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.3; }
}

@media (max-width: 900px) {
  .main-layout {
    flex-direction: column;
  }
  .case-sidebar {
    width: 100%;
    max-height: 200px;
  }
  .top-bar {
    flex-direction: column;
    gap: 12px;
  }
  .progress-inline {
    max-width: 100%;
  }
}
</style>