<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  getTestExecutionStatus,
  cancelTestExecution,
  listTestReports,
  getTestReportDetail,
  getCaseHtmlUrl,
  getTestReviewArtifactUrl,
} from '../api'
import type {
  TestExecutionStatus,
  TestReportSummary,
  TestReportDetail,
  TestCaseResult,
} from '../types'
import { ElMessage } from 'element-plus/es/components/message/index'
import { originalFailureReason, reviewObservation } from '../features/tasks/testResultReview'

const { t } = useI18n()
const props = defineProps<{ modelValue: boolean; taskId: string }>()
const emit = defineEmits<{ (e: 'update:modelValue', val: boolean): void }>()

const loading = ref(false)
const reports = ref<TestReportSummary[]>([])
const selectedExecId = ref<string | null>(null)
const reportDetail = ref<TestReportDetail | null>(null)
const detailLoading = ref(false)

const currentStatus = ref<TestExecutionStatus | null>(null)
const isRunning = ref(false)
const pollTimer = ref<ReturnType<typeof setInterval> | null>(null)

const htmlViewerVisible = ref(false)
const htmlViewerUrl = ref('')
const htmlViewerTitle = ref('')

const progressPercent = computed(() => {
  if (!currentStatus.value || currentStatus.value.total_cases === 0) return 0
  const p = currentStatus.value.progress
  return Math.round((p.executed / currentStatus.value.total_cases) * 100)
})

const selectedSummary = computed(() => {
  return reports.value.find((r) => r.exec_id === selectedExecId.value) || null
})

const passRateNum = computed(() => {
  if (!selectedSummary.value || selectedSummary.value.total_cases === 0) return 0
  return Math.round((selectedSummary.value.pass_count / selectedSummary.value.total_cases) * 100)
})

const circumference = 2 * Math.PI * 52
const strokeDashoffset = computed(() => {
  return circumference - (passRateNum.value / 100) * circumference
})

watch(
  () => props.modelValue,
  async (visible) => {
    if (visible && props.taskId) {
      await loadReports()
      await checkRunningStatus()
    } else {
      stopPolling()
    }
  },
)

async function loadReports() {
  loading.value = true
  try {
    const res = await listTestReports(props.taskId)
    reports.value = res.data
    if (reports.value.length > 0) {
      const runningReport = reports.value.find((r) => r.status === 'running')
      const selectedReport = reports.value.find((r) => r.exec_id === selectedExecId.value)
      const target = runningReport || selectedReport || reports.value[0]
      selectedExecId.value = target.exec_id
      await loadReportDetail(target.exec_id)
    } else {
      selectedExecId.value = null
      reportDetail.value = null
    }
  } catch (e: any) {
    if (e.response?.status !== 404) {
      console.error(e)
    }
    reports.value = []
    selectedExecId.value = null
    reportDetail.value = null
  } finally {
    loading.value = false
  }
}

async function loadReportDetail(execId: string) {
  detailLoading.value = true
  reportDetail.value = null
  try {
    const res = await getTestReportDetail(props.taskId, execId)
    reportDetail.value = res.data
  } catch (e) {
    console.error(e)
  } finally {
    detailLoading.value = false
  }
}

async function selectReport(execId: string) {
  selectedExecId.value = execId
  await loadReportDetail(execId)
}

async function checkRunningStatus() {
  try {
    const res = await getTestExecutionStatus(props.taskId)
    if (res.data.status === 'running') {
      isRunning.value = true
      currentStatus.value = res.data
      startPolling()
    }
  } catch (e: any) {
    if (e.response?.status !== 404) {
      console.error(e)
    }
  }
}

async function handleCancel() {
  try {
    await cancelTestExecution(props.taskId)
    stopPolling()
    isRunning.value = false
    ElMessage.success(t('testReport.cancelled'))
    await loadReports()
  } catch (e) {
    console.error(e)
  }
}

function startPolling() {
  stopPolling()
  pollTimer.value = setInterval(async () => {
    try {
      const res = await getTestExecutionStatus(props.taskId)
      currentStatus.value = res.data
      if (res.data.status !== 'running') {
        isRunning.value = false
        stopPolling()
        await loadReports()
        if (selectedExecId.value) {
          await loadReportDetail(selectedExecId.value)
        }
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

function viewCaseHtml(caseResult: TestCaseResult) {
  if (!selectedExecId.value) return
  const caseDir = caseResult.case_dir || caseResult.report_dir.split(/[\\/]/).pop() || ''
  if (!caseDir) return
  htmlViewerUrl.value = getCaseHtmlUrl(props.taskId, selectedExecId.value, caseDir)
  htmlViewerTitle.value = caseResult.case_name || caseResult.uuid || t('testReport.title')
  htmlViewerVisible.value = true
}

function reviewArtifactUrl(path: string | null | undefined): string {
  if (!selectedExecId.value || !path) return '#'
  return getTestReviewArtifactUrl(props.taskId, selectedExecId.value, path)
}

function reviewStatusLabel(status: string | null | undefined): string {
  if (!status) return t('testReport.reviewNotAvailable')
  if (status === 'completed') return t('testReport.reviewCompleted')
  if (status === 'running') return t('testReport.reviewRunning')
  if (status === 'disabled') return t('testReport.reviewDisabled')
  return t('testReport.reviewFailed')
}

function formatDuration(seconds: number | undefined | null): string {
  if (!seconds) return '-'
  if (seconds < 60) return `${seconds.toFixed(1)}s`
  const m = Math.floor(seconds / 60)
  const s = Math.round(seconds % 60)
  return `${m}m${s}s`
}

function formatTimestamp(ts: string | null | undefined): string {
  if (!ts) return '-'
  return ts.replace('_', ' ').replace(/-/g, (m, i) => (i > 2 ? '-' : m))
}

function getStatusColor(status: string): string {
  switch (status) {
    case 'PASS':
      return '#34c759'
    case 'FAIL':
      return '#ef4444'
    default:
      return '#9ca3af'
  }
}

function getStatusLabel(status: string): string {
  switch (status) {
    case 'PASS':
      return t('testExecution.passed')
    case 'FAIL':
      return t('testExecution.failed')
    default:
      return t('testExecution.unknown')
  }
}

function getReportStatusInfo(status: string): { label: string; color: string; bg: string } {
  switch (status) {
    case 'running':
      return { label: t('testReport.running'), color: '#4f6ef', bg: 'rgba(79, 110, 255, 0.12)' }
    case 'completed':
      return { label: t('pipeline.completed'), color: '#34c759', bg: 'rgba(52, 199, 89, 0.12)' }
    case 'failed':
      return { label: t('pipeline.failed'), color: '#ef4444', bg: 'rgba(239, 68, 68, 0.12)' }
    default:
      return { label: t('testExecution.unknown'), color: '#9ca3af', bg: 'rgba(156, 163, 175, 0.12)' }
  }
}
</script>

<template>
  <ElDialog
    :model-value="modelValue"
    @update:model-value="emit('update:modelValue', $event)"
    :title="t('testReport.title')"
    width="90%"
    top="3vh"
    :close-on-click-modal="false"
    class="test-report-dialog"
  >
    <div class="report-layout">
      <!-- 左侧：执行历史 -->
      <div class="report-sidebar">
        <div class="sidebar-header">
          <span class="sidebar-title">{{ t('testReport.executionHistory') }}</span>
          <button class="refresh-btn" @click="loadReports" :disabled="loading">
            {{ loading ? '...' : '↻' }}
          </button>
        </div>
        <div class="sidebar-list">
          <div v-if="reports.length === 0 && !loading" class="sidebar-empty">
            {{ t('testReport.noExecutionRecords') }}
          </div>
          <div
            v-for="report in reports"
            :key="report.exec_id"
            class="report-item"
            :class="{ active: report.exec_id === selectedExecId }"
            @click="selectReport(report.exec_id)"
          >
            <div class="report-item-header">
              <span class="report-time">{{ formatTimestamp(report.timestamp) }}</span>
              <span
                class="report-rate"
                :class="{
                  'rate-high': parseFloat(report.pass_rate) >= 80,
                  'rate-mid': parseFloat(report.pass_rate) >= 50 && parseFloat(report.pass_rate) < 80,
                  'rate-low': parseFloat(report.pass_rate) < 50,
                }"
              >{{ report.pass_rate }}</span>
            </div>
            <div class="report-item-stats">
              <span class="mini-stat pass">✓{{ report.pass_count }}</span>
              <span class="mini-stat fail">✗{{ report.fail_count }}</span>
              <span class="mini-stat unknown">?{{ report.unknown_count }}</span>
              <span class="mini-stat total">/{{ report.total_cases }}</span>
              <span
                class="report-status-badge"
                :style="{
                  color: getReportStatusInfo(report.status).color,
                  background: getReportStatusInfo(report.status).bg,
                }"
              >{{ getReportStatusInfo(report.status).label }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 右侧：报告详情 -->
      <div class="report-main">
        <div v-if="loading" class="main-loading">
          <div class="loading-spinner"></div>
          <span class="ml-3 text-[var(--text-muted)]">{{ t('common.loading') }}</span>
        </div>

        <div v-else-if="!selectedSummary" class="main-empty">
          <div class="empty-icon">📋</div>
          <p class="empty-text">{{ t('testReport.noReportTitle') }}</p>
          <p class="empty-sub">{{ t('testReport.noReportDesc') }}</p>
        </div>

        <div v-else class="report-content">
          <!-- 报告头部 + 通过率环形图 -->
          <div class="report-header">
            <div class="report-meta">
              <h3 class="report-title-text">{{ t('testReport.executionReport') }}</h3>
              <p class="report-time-range">
                {{ formatTimestamp(selectedSummary.start_time) }}
                <span v-if="selectedSummary.end_time">
                  → {{ formatTimestamp(selectedSummary.end_time) }}
                </span>
              </p>
              <div v-if="reportDetail?.review_enabled || selectedSummary.review_enabled" class="review-summary-bar">
                <span class="review-summary-label">{{ t('testReport.resultReview') }}</span>
                <span class="review-status-badge">{{ reviewStatusLabel(reportDetail?.review_status || selectedSummary.review_status) }}</span>
                <a
                  v-if="reportDetail?.review_report_path"
                  class="review-link"
                  :href="reviewArtifactUrl(reportDetail.review_report_path)"
                  target="_blank"
                  rel="noopener"
                >{{ t('testReport.viewReviewReport') }}</a>
              </div>
            </div>
            <div class="pass-rate-ring">
              <svg width="120" height="120" viewBox="0 0 120 120">
                <circle cx="60" cy="60" r="52" fill="none" stroke="#e5e7eb" stroke-width="8" />
                <circle
                  cx="60"
                  cy="60"
                  r="52"
                  fill="none"
                  :stroke="passRateNum >= 80 ? '#34c759' : passRateNum >= 50 ? '#f59e0b' : '#ef4444'"
                  stroke-width="8"
                  stroke-linecap="round"
                  :stroke-dasharray="circumference"
                  :stroke-dashoffset="strokeDashoffset"
                  transform="rotate(-90 60 60)"
                  style="transition: stroke-dashoffset 0.6s ease"
                />
              </svg>
              <div class="ring-center">
                <span class="ring-num">{{ passRateNum }}%</span>
                <span class="ring-label">{{ t('testReport.passRate') }}</span>
              </div>
            </div>
          </div>

          <!-- 统计卡片 -->
          <div class="stat-cards">
            <div class="stat-card pass">
              <span class="stat-icon">✅</span>
              <span class="stat-num">{{ selectedSummary.pass_count }}</span>
              <span class="stat-label">{{ t('testExecution.passed') }}</span>
            </div>
            <div class="stat-card fail">
              <span class="stat-icon">❌</span>
              <span class="stat-num">{{ selectedSummary.fail_count }}</span>
              <span class="stat-label">{{ t('testExecution.failed') }}</span>
            </div>
            <div class="stat-card unknown">
              <span class="stat-icon">❓</span>
              <span class="stat-num">{{ selectedSummary.unknown_count }}</span>
              <span class="stat-label">{{ t('testExecution.unknown') }}</span>
            </div>
            <div class="stat-card total">
              <span class="stat-icon">📊</span>
              <span class="stat-num">{{ selectedSummary.total_cases }}</span>
              <span class="stat-label">{{ t('testReport.total') }}</span>
            </div>
          </div>

          <!-- 执行中进度条 -->
          <div
            v-if="isRunning && currentStatus && selectedSummary?.status === 'running'"
            class="running-banner"
          >
            <div class="running-info">
              <span class="running-pulse">●</span>
              <span class="running-text">{{ t('testReport.running') }}</span>
              <span class="running-count">
                {{ currentStatus.progress.executed }} / {{ currentStatus.total_cases }}
              </span>
            </div>
            <div class="running-progress">
              <div class="running-progress-bar" :style="{ width: progressPercent + '%' }"></div>
            </div>
            <button class="cancel-btn" @click="handleCancel">{{ t('common.cancel') }}</button>
          </div>

          <!-- 用例明细 -->
          <div class="cases-section">
            <div class="cases-header">
              <span class="cases-title">{{ t('testReport.caseDetails') }}</span>
              <span class="cases-count">{{ t('testReport.caseCount', { count: reportDetail?.cases.length || 0 }) }}</span>
            </div>

            <div v-if="detailLoading" class="cases-loading">
              <div class="loading-spinner small"></div>
              <span class="ml-2 text-[var(--text-muted)] text-sm">{{ t('testReport.loadingCases') }}</span>
            </div>

            <div v-else-if="reportDetail && reportDetail.cases.length > 0" class="cases-list">
              <div
                v-for="caseResult in reportDetail.cases"
                :key="caseResult.uuid || caseResult.exec_index"
                class="case-item"
              >
                <div
                  class="case-status-bar"
                  :style="{ background: getStatusColor(caseResult.status) }"
                ></div>
                <div class="case-info">
                  <div class="case-name-row">
                    <span class="case-index">#{{ caseResult.exec_index }}</span>
                    <span class="case-name">{{ caseResult.case_name || caseResult.uuid }}</span>
                  </div>
                  <div class="case-meta">
                    <span
                      class="case-badge"
                      :style="{
                        background: getStatusColor(caseResult.status) + '20',
                        color: getStatusColor(caseResult.status),
                      }"
                    >
                      {{ getStatusLabel(caseResult.status) }}
                    </span>
                    <span class="case-duration">
                      ⏱ {{ formatDuration(caseResult.duration_seconds) }}
                    </span>
                  </div>
                  <div v-if="caseResult.status === 'FAIL'" class="case-reason" data-testid="original-failure-reason">
                    <span class="reason-label">{{ t('testReport.originalFailureReason') }}</span>
                    <span>{{ originalFailureReason(caseResult) || t('testReport.executionFailedReason') }}</span>
                  </div>
                  <div v-if="caseResult.review_status || caseResult.review_reason" class="case-review">
                    <span class="reason-label">{{ t('testReport.reviewReason') }}</span>
                    <span>{{ reviewObservation(caseResult) || reviewStatusLabel(caseResult.review_status) }}</span>
                  </div>
                </div>
                <div class="case-actions">
                  <button v-if="caseResult.report_dir" class="view-report-btn" @click="viewCaseHtml(caseResult)">
                    {{ t('testReport.viewReport') }}
                  </button>
                  <a
                    v-if="caseResult.review_report_path"
                    class="view-report-btn review-link-button"
                    :href="reviewArtifactUrl(caseResult.review_report_path)"
                    target="_blank"
                    rel="noopener"
                  >{{ t('testReport.viewReviewReport') }}</a>
                  <a
                    v-if="caseResult.evidence_package_path"
                    class="view-report-btn review-link-button"
                    :href="reviewArtifactUrl(caseResult.evidence_package_path)"
                    target="_blank"
                    rel="noopener"
                  >{{ t('testReport.viewEvidence') }}</a>
                </div>
              </div>
            </div>

            <div v-else class="cases-empty">
              <span class="text-[var(--text-muted)] text-sm">{{ t('testReport.noCaseData') }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- HTML 报告查看器 -->
    <ElDialog
      v-model="htmlViewerVisible"
      :title="htmlViewerTitle"
      width="96%"
      top="1vh"
      :close-on-click-modal="true"
      class="html-viewer-dialog"
      append-to-body
    >
      <iframe
        v-if="htmlViewerVisible"
        :src="htmlViewerUrl"
        class="html-iframe"
        frameborder="0"
      />
    </ElDialog>
  </ElDialog>
</template>

<style scoped>
.test-report-dialog :deep(.el-dialog__body) {
  padding: 0;
  overflow: hidden;
}

.report-layout {
  display: flex;
  height: 78vh;
  overflow: hidden;
}

/* === 左侧侧边栏 === */
.report-sidebar {
  width: 240px;
  flex-shrink: 0;
  border-right: 1px solid var(--border-subtle, #e5e7eb);
  display: flex;
  flex-direction: column;
  background: var(--bg-page, #f9fafb);
}

.sidebar-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-subtle, #e5e7eb);
}

.sidebar-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary, #111827);
}

.refresh-btn {
  background: none;
  border: 1px solid var(--border-subtle, #e5e7eb);
  border-radius: 4px;
  padding: 2px 8px;
  cursor: pointer;
  font-size: 14px;
  color: var(--text-muted, #9ca3af);
  transition: all 0.15s;
}

.refresh-btn:hover:not(:disabled) {
  color: var(--accent-blue, #4f6ef);
  border-color: var(--accent-blue, #4f6ef);
}

.refresh-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.sidebar-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.sidebar-empty {
  text-align: center;
  padding: 32px 0;
  font-size: 12px;
  color: var(--text-muted, #9ca3af);
}

.report-item {
  padding: 10px 12px;
  border-radius: 6px;
  cursor: pointer;
  margin-bottom: 4px;
  transition: all 0.15s;
  border: 1px solid transparent;
}

.report-item:hover {
  background: rgba(79, 110, 255, 0.04);
}

.report-item.active {
  background: rgba(79, 110, 255, 0.08);
  border-color: rgba(79, 110, 255, 0.2);
}

.report-item-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
}

.report-time {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary, #111827);
}

.report-rate {
  font-size: 13px;
  font-weight: 700;
  font-family: 'JetBrains Mono', monospace;
}

.rate-high {
  color: #34c759;
}

.rate-mid {
  color: #f59e0b;
}

.rate-low {
  color: #ef4444;
}

.report-item-stats {
  display: flex;
  gap: 8px;
  font-size: 11px;
  font-family: 'JetBrains Mono', monospace;
}

.mini-stat.pass {
  color: #34c759;
}

.mini-stat.fail {
  color: #ef4444;
}

.mini-stat.unknown {
  color: #9ca3af;
}

.mini-stat.total {
  color: var(--text-muted, #9ca3af);
}

.report-status-badge {
  margin-left: auto;
  font-size: 10px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 4px;
  white-space: nowrap;
}

/* === 右侧主区域 === */
.report-main {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
  min-width: 0;
}

.main-loading,
.main-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
}

.loading-spinner {
  width: 28px;
  height: 28px;
  border: 2px solid var(--border-subtle, #e5e7eb);
  border-top-color: var(--accent-blue, #4f6ef);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

.loading-spinner.small {
  width: 16px;
  height: 16px;
  border-width: 1.5px;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.empty-icon {
  font-size: 48px;
  margin-bottom: 12px;
  opacity: 0.4;
}

.empty-text {
  font-size: 14px;
  color: var(--text-secondary, #6b7280);
  margin-bottom: 4px;
}

.empty-sub {
  font-size: 12px;
  color: var(--text-muted, #9ca3af);
}

.report-content {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* === 报告头部 === */
.report-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: var(--bg-card, #fff);
  border: 1px solid var(--border-subtle, #e5e7eb);
  border-radius: 10px;
  padding: 20px 24px;
}

.report-meta {
  flex: 1;
}

.report-title-text {
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary, #111827);
  margin-bottom: 4px;
}

.report-time-range {
  font-size: 13px;
  color: var(--text-muted, #9ca3af);
  font-family: 'JetBrains Mono', monospace;
}

.summary-report-btn {
  margin-top: 10px;
  background: rgba(79, 110, 255, 0.08);
  color: #4f6ef;
  border: 1px solid rgba(79, 110, 255, 0.2);
  border-radius: 6px;
  padding: 5px 12px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
}

.summary-report-btn:hover {
  background: rgba(79, 110, 255, 0.15);
}

.pass-rate-ring {
  position: relative;
  width: 120px;
  height: 120px;
  flex-shrink: 0;
}

.ring-center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}

.ring-num {
  font-size: 22px;
  font-weight: 700;
  font-family: 'JetBrains Mono', monospace;
  color: var(--text-primary, #111827);
}

.ring-label {
  font-size: 11px;
  color: var(--text-muted, #9ca3af);
}

/* === 统计卡片 === */
.stat-cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

.stat-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 16px 12px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle, #e5e7eb);
  background: var(--bg-card, #fff);
  transition: transform 0.15s;
}

.stat-card:hover {
  transform: translateY(-2px);
}

.stat-card.pass {
  border-color: rgba(52, 199, 89, 0.2);
  background: rgba(52, 199, 89, 0.03);
}

.stat-card.fail {
  border-color: rgba(239, 68, 68, 0.2);
  background: rgba(239, 68, 68, 0.03);
}

.stat-card.unknown {
  border-color: rgba(156, 163, 175, 0.2);
  background: rgba(156, 163, 175, 0.03);
}

.stat-card.total {
  border-color: rgba(79, 110, 255, 0.2);
  background: rgba(79, 110, 255, 0.03);
}

.stat-icon {
  font-size: 20px;
  margin-bottom: 4px;
}

.stat-num {
  font-size: 28px;
  font-weight: 700;
  font-family: 'JetBrains Mono', monospace;
  line-height: 1;
}

.stat-card.pass .stat-num {
  color: #34c759;
}

.stat-card.fail .stat-num {
  color: #ef4444;
}

.stat-card.unknown .stat-num {
  color: #9ca3af;
}

.stat-card.total .stat-num {
  color: #4f6ef;
}

.stat-label {
  font-size: 12px;
  color: var(--text-muted, #9ca3af);
  margin-top: 4px;
}

/* === 执行中进度条 === */
.running-banner {
  display: flex;
  align-items: center;
  gap: 16px;
  background: rgba(79, 110, 255, 0.05);
  border: 1px solid rgba(79, 110, 255, 0.2);
  border-radius: 10px;
  padding: 12px 16px;
}

.running-info {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.running-pulse {
  color: #4f6ef;
  font-size: 10px;
  animation: pulse-anim 1.5s ease-in-out infinite;
}

@keyframes pulse-anim {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.3;
  }
}

.running-text {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary, #111827);
}

.running-count {
  font-size: 13px;
  font-family: 'JetBrains Mono', monospace;
  color: #4f6ef;
  font-weight: 700;
}

.running-progress {
  flex: 1;
  height: 6px;
  background: rgba(79, 110, 255, 0.1);
  border-radius: 3px;
  overflow: hidden;
}

.running-progress-bar {
  height: 100%;
  background: #4f6ef;
  border-radius: 3px;
  transition: width 0.3s ease;
}

.cancel-btn {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: 6px;
  padding: 4px 14px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
}

.cancel-btn:hover {
  background: rgba(239, 68, 68, 0.2);
}

/* === 用例明细 === */
.cases-section {
  background: var(--bg-card, #fff);
  border: 1px solid var(--border-subtle, #e5e7eb);
  border-radius: 10px;
  overflow: hidden;
}

.cases-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-subtle, #e5e7eb);
  background: var(--bg-page, #f9fafb);
}

.cases-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary, #111827);
}

.cases-count {
  font-size: 12px;
  color: var(--text-muted, #9ca3af);
}

.cases-loading,
.cases-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px 0;
}

.cases-list {
  max-height: 400px;
  overflow-y: auto;
}

.case-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--border-subtle, #e5e7eb);
  transition: background 0.15s;
}

.case-item:last-child {
  border-bottom: none;
}

.case-item:hover {
  background: rgba(79, 110, 255, 0.02);
}

.case-status-bar {
  width: 4px;
  height: 32px;
  border-radius: 2px;
  flex-shrink: 0;
}

.case-info {
  flex: 1;
  min-width: 0;
}

.case-actions {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 6px;
}

.case-reason,
.case-review {
  display: flex;
  gap: 6px;
  margin-top: 6px;
  color: var(--text-secondary, #4b5563);
  font-size: 11px;
  line-height: 1.45;
  word-break: break-word;
}

.case-review {
  color: #7c5ce0;
}

.reason-label {
  flex-shrink: 0;
  color: var(--text-muted, #9ca3af);
}

.review-summary-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  font-size: 11px;
}

.review-summary-label,
.review-status-badge {
  color: var(--text-muted, #9ca3af);
}

.review-status-badge {
  border-radius: 4px;
  background: rgba(124, 92, 224, 0.1);
  padding: 2px 7px;
  color: #7c5ce0;
}

.review-link {
  color: var(--accent-blue, #4f6ef);
  text-decoration: none;
}

.review-link:hover {
  text-decoration: underline;
}

.case-name-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}

.case-index {
  font-size: 11px;
  font-family: 'JetBrains Mono', monospace;
  color: var(--text-muted, #9ca3af);
  flex-shrink: 0;
}

.case-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary, #111827);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.case-meta {
  display: flex;
  align-items: center;
  gap: 10px;
}

.case-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 4px;
}

.case-duration {
  font-size: 11px;
  color: var(--text-muted, #9ca3af);
  font-family: 'JetBrains Mono', monospace;
}

.view-report-btn {
  background: rgba(79, 110, 255, 0.08);
  color: #4f6ef;
  border: 1px solid rgba(79, 110, 255, 0.2);
  border-radius: 6px;
  padding: 4px 12px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
  white-space: nowrap;
}

.review-link-button {
  display: inline-flex;
  align-items: center;
  text-decoration: none;
}

.view-report-btn:hover {
  background: rgba(79, 110, 255, 0.15);
}

.html-iframe {
  width: 100%;
  height: 100%;
  border: none;
}
</style>

<style>
.html-viewer-dialog.el-dialog {
  display: flex;
  flex-direction: column;
  margin: 1vh auto 1vh;
  height: calc(100vh - 2vh);
}

.html-viewer-dialog .el-dialog__header {
  flex-shrink: 0;
}

.html-viewer-dialog .el-dialog__body {
  padding: 0;
  flex: 1;
  overflow: hidden;
}

.html-viewer-dialog .html-iframe {
  width: 100%;
  height: 100%;
  border: none;
}
</style>
