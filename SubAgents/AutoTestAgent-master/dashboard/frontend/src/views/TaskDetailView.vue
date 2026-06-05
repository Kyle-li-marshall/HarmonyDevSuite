<template>
  <div class="task-detail-page">
    <template v-if="task">
      <section class="task-info-card">
        <header class="card-header">
          <div class="header-left">
            <button class="nav-back-btn" @click="goBack">
              <IconArrowLeft :size="16" />
              <span>返回列表</span>
            </button>
            <h1 class="task-title" :title="task?.task_name ?? undefined">{{ task?.task_name || '任务详情' }}</h1>
            <span v-if="isRunning" class="status-running">
              <span class="status-running-dot"></span>
              执行中
            </span>
            <UiTag v-else-if="task" :type="statusType(task.status)" size="small" effect="dark" class="status-tag">
              {{ statusText(task.status) }}
            </UiTag>
            <span v-if="task && task.task !== task.task_name" class="task-desc" :title="task.task">{{ task.task }}</span>
          </div>
          <div class="header-right">
            <div class="header-meta">
              <div class="meta-chip meta-chip-icon">
                <IconCalendar :size="14" />
                <span class="meta-k">创建</span>
                <span class="meta-v">{{ formatDate(task.created_at) }} {{ formatTimeOnly(task.created_at) }}</span>
              </div>
              <div v-if="!isRunning" class="meta-chip meta-chip-icon">
                <IconCheck :size="14" />
                <span class="meta-k">完成</span>
                <span class="meta-v">{{ formatDate(task.updated_at) }} {{ formatTimeOnly(task.updated_at) }}</span>
              </div>
              <div class="meta-divider"></div>
              <div v-if="batchCases.length > 0" class="meta-stats">
                <div class="stat-item stat-pass">
                  <span class="stat-num">{{ batchPassCount }}</span>
                  <span class="stat-label">通过</span>
                </div>
                <div class="stat-item stat-fail">
                  <span class="stat-num">{{ batchFailCount }}</span>
                  <span class="stat-label">失败</span>
                </div>
                <div v-if="batchUnknownCount > 0" class="stat-item stat-unknown">
                  <span class="stat-num">{{ batchUnknownCount }}</span>
                  <span class="stat-label">未知</span>
                </div>
                <div class="stat-item stat-pending">
                  <span class="stat-num">{{ batchPendingCount }}</span>
                  <span class="stat-label">待执行</span>
                </div>
              </div>
              <div v-if="batchCases.length > 1" class="meta-chip meta-chip-highlight">
                <span class="meta-k">用例</span>
                <span class="meta-v meta-v-bold">{{ batchCases.length }}</span>
              </div>
              <div class="meta-chip meta-chip-highlight">
                <span class="meta-k">耗时</span>
                <span class="meta-v meta-v-bold">{{ elapsedDuration }}</span>
              </div>
            </div>
            <div class="header-actions">
              <UiButton v-if="task?.comparison_group_id && !isRunning" size="small" @click="viewComparisonReport">
                <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style="margin-right:2px"><path d="M2 4h4v6H2V4zm6-2h4v10H8V2z" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                查看对比报告
              </UiButton>
              <UiButton v-if="isRunning" type="danger" size="small" @click="handleStop">
                <IconClose :size="16" />
                停止
              </UiButton>
              <UiButton v-if="task?.status === 'interrupted' || ((task?.status === 'failed' || task?.status === 'cancelled') && batchCases.length > 0)" type="primary" size="small" @click="handleResume">
                <IconRefresh :size="16" />
                继续执行
              </UiButton>
              <UiButton v-if="!isTaskAnalyzing && (task?.status === 'completed' || batchCases.some(c => c.status === 'PASS' || c.status === 'FAIL'))" size="small" @click="startTaskAnalysis">
                <IconSparkles :size="16" />
                任务分析
              </UiButton>
              <UiButton v-if="isTaskAnalyzing" size="small" type="danger" @click="stopTaskAnalysis">
                停止分析
              </UiButton>
              <UiButton v-if="task && !isRunning && task?.status !== 'interrupted' && !((task?.status === 'failed' || task?.status === 'cancelled') && batchCases.length > 0)" size="small" @click="handleRerun">
                <IconRefresh :size="16" />
                重新执行
              </UiButton>
              <UiButton type="danger" size="small" @click="handleDelete">删除</UiButton>
            </div>
          </div>
        </header>
      </section>

      <section v-if="selectedCaseData" class="exec-section">
        <CaseExecutionDetail
          :report-data="caseReportData"
          :status="selectedCaseData.status"
          :result="selectedCaseData.reason"
          :case-index="selectedCaseData.exec_index"
          :case-desc="selectedCaseData.test_steps"
          :batch-cases="batchCases"
          @select-case="selectCaseFromDropdown"
          @view-api-record="openApiRecordDrawer"
        >
          <template #topbar-right>
            <div class="action-row">
              <UiButton type="primary" :disabled="selectedCaseData.status !== 'PASS' && selectedCaseData.status !== 'FAIL' && selectedCaseData.status !== 'UNKNOWN'" @click="viewCaseReport">
                <IconDocument :size="16" />
                查看报告
              </UiButton>
              <UiButton :disabled="isAnalyzing || (selectedCaseData.status !== 'PASS' && selectedCaseData.status !== 'FAIL' && selectedCaseData.status !== 'UNKNOWN')" @click="startCaseAnalysis">
                <IconSparkles :size="16" />
                {{ isAnalyzing ? '分析中...' : '用例分析' }}
              </UiButton>
              <UiButton :disabled="!batchCaseHasDebugSession || (selectedCaseData.status !== 'PASS' && selectedCaseData.status !== 'FAIL' && selectedCaseData.status !== 'UNKNOWN')" @click="goToCaseDebug">
                <IconChat :size="16" />
                调试对话
              </UiButton>
            </div>
            <div class="action-row">
              <UiButton @click="logDrawerOpen = true">
                <IconMonitor :size="16" />
                查看日志
              </UiButton>
              <UiButton :disabled="selectedCaseData.status !== 'PASS' && selectedCaseData.status !== 'FAIL' && selectedCaseData.status !== 'UNKNOWN'" @click="annotationModalOpen = true">
                <IconDocument :size="16" />
                用例标注
              </UiButton>
              <UiButton @click="handleOpenCaseDir">
                <IconFolder :size="16" />
                打开目录
              </UiButton>
            </div>
          </template>
        </CaseExecutionDetail>
      </section>
    </template>

    <div v-else-if="loading" class="loading-state">
      <IconLoading :size="32" class="icon-spin" />
      <p>加载中...</p>
    </div>

    <TaskLogDrawer
      v-model="logDrawerOpen"
      :log-content="currentLog"
    />

    <TaskAnalysisDrawer
      v-model="analysisDrawerOpen"
      :title="analysisTitle"
      :content="analysisContent"
      :is-analyzing="isAnalyzing"
      :is-task-analyzing="isTaskAnalyzing"
      :task-progress="taskAnalysisProgress"
      :task-progress-text="taskAnalysisProgressText"
      @close="closeAnalysisDrawer"
    />

    <UiModal v-model="annotationModalOpen" title="人工标注" :width="420">
      <CaseAnnotationPanel
        v-if="annotationTargetUuid"
        :case-uuid="annotationTargetUuid"
        :annotation="annotationTargetData"
        :last-run-status="annotationTargetStatus"
        @saved="onAnnotationSaved"
      />
    </UiModal>

    <UiModal v-model="resumeModalOpen" :width="480" class="resume-modal">
      <template #header>
        <div class="dialog-header">
          <div class="dialog-icon">
            <svg width="18" height="18" viewBox="0 0 14 14" fill="none"><path d="M3 1.5l9 5.5-9 5.5V1.5z" fill="currentColor"/></svg>
          </div>
          <div>
            <h3>继续执行任务</h3>
            <p class="dialog-sub">将从第 {{ resumeStartIndex + 1 }} 个用例开始执行（共 {{ batchCases.length }} 个）</p>
          </div>
        </div>
      </template>
      <p class="resume-hint">选择从哪个用例开始继续执行：</p>
      <div class="resume-case-list">
        <div
          v-for="(c, idx) in batchCases"
          :key="c.exec_index"
          class="resume-case-item"
          :class="{
            'resume-case-pass': c.status === 'PASS',
            'resume-case-fail': c.status === 'FAIL',
            'resume-case-pending': c.status === 'pending' || c.status === 'UNKNOWN',
            'resume-case-selected': resumeStartIndex === idx
          }"
          @click="resumeStartIndex = idx"
        >
          <span class="resume-case-index">{{ String(c.exec_index).padStart(3, '0') }}</span>
          <span class="resume-case-name" :title="c.case_name">{{ c.case_name }}</span>
          <UiTag :type="c.status === 'PASS' ? 'success' : c.status === 'FAIL' ? 'danger' : 'info'" size="small">{{ c.status }}</UiTag>
        </div>
      </div>
      <template #footer>
        <UiButton @click="resumeModalOpen = false">取消</UiButton>
        <UiButton type="primary" @click="confirmResume">开始执行</UiButton>
      </template>
    </UiModal>

    <UiModal v-model="promptMissingModalOpen" title="提示词未配置" size="small">
      <div class="prompt-missing-content">
        <p>当前未配置{{ promptMissingCategory }}的默认提示词。</p>
        <p>请前往「Prompt管理」页面创建并设置默认提示词后重试。</p>
      </div>
      <template #footer>
        <UiButton @click="promptMissingModalOpen = false">取消</UiButton>
        <UiButton type="primary" @click="goToPromptManagement">前往Prompt管理</UiButton>
      </template>
    </UiModal>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useWebSocket } from '@/composables/useWebSocket'
import { UiButton, UiTag, UiModal, IconArrowLeft, IconLoading, IconDocument, IconMonitor, IconChat, IconClose, IconRefresh, IconCalendar, IconCheck, IconSparkles, IconFolder, Toast, confirm } from '@/ui'
import { getTask, deleteTask, createTask, getTaskCases, getTaskCaseLog, getTaskCaseReportData, getTaskCaseReportUrl, checkBatchCaseDebugSession, analyzeCase, analyzeTask, cancelTask, resumeTask, openBatchCaseDir, listAnalysisPrompts } from '@/api'
import type { TaskStatus, ReportData, BatchCaseResult, CaseAnnotation } from '@/types'
import CaseExecutionDetail from '@/components/CaseExecutionDetail.vue'
import CaseAnnotationPanel from '@/components/CaseAnnotation.vue'
import TaskLogDrawer from '@/components/task/TaskLogDrawer.vue'
import TaskAnalysisDrawer from '@/components/task/TaskAnalysisDrawer.vue'

const { on } = useWebSocket()

const props = defineProps<{ id: string }>()
const router = useRouter()
const task = ref<TaskStatus | null>(null)
const loading = ref(true)
const logDrawerOpen = ref(false)
const annotationModalOpen = ref(false)
const resumeModalOpen = ref(false)
const resumeStartIndex = ref(0)
const promptMissingModalOpen = ref(false)
const promptMissingCategory = ref('')
let pollTimer: ReturnType<typeof setInterval> | null = null
let lastCaseCompleteSteps = 0

async function checkDefaultPrompt(category: 'case' | 'task'): Promise<boolean> {
  try {
    const prompts = await listAnalysisPrompts(category)
    const hasDefault = prompts.some(p => p.is_default)
    if (!hasDefault) {
      promptMissingCategory.value = category === 'case' ? '用例分析' : '任务分析'
      promptMissingModalOpen.value = true
      return false
    }
    return true
  } catch {
    promptMissingCategory.value = category === 'case' ? '用例分析' : '任务分析'
    promptMissingModalOpen.value = true
    return false
  }
}

function goToPromptManagement() {
  promptMissingModalOpen.value = false
  router.push('/prompts')
}

function openApiRecordDrawer(stepNumber: number) {
  router.push({
    name: 'api-test',
    query: {
      taskId: props.id,
      execIndex: selectedCaseData.value?.exec_index ?? 0,
    },
    state: { stepNumber },
  })
}

function countCompleteSteps(data: ReportData | null): number {
  if (!data?.events) return 0
  return data.events.length
}

const batchCases = ref<BatchCaseResult[]>([])
const selectedCaseIndex = ref<number>(0)
const caseLog = ref('')
const caseReportData = ref<ReportData | null>(null)
const batchCaseHasDebugSession = ref(false)

let lastSelectedCaseStatus: string | null = null

const analysisDrawerOpen = ref(false)
const analysisTitle = ref('用例分析')
const analysisContent = ref('')
const isAnalyzing = ref(false)
const isTaskAnalyzing = ref(false)
const taskAnalysisProgress = ref(0)
const taskAnalysisProgressText = ref('')
let analysisController: AbortController | null = null

async function startCaseAnalysis() {
  if (!selectedCaseData.value || isAnalyzing.value) return
  
  const hasPrompt = await checkDefaultPrompt('case')
  if (!hasPrompt) return
  
  isAnalyzing.value = true
  analysisContent.value = ''
  analysisTitle.value = '用例分析'
  analysisDrawerOpen.value = true
  analysisController = new AbortController()

  const reportDir = selectedCaseData.value?.report_dir || ''

  try {
    const response = await analyzeCase(caseReportData.value!, reportDir, analysisController.signal)
    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: '分析请求失败' }))
      analysisContent.value = `**错误**: ${err.detail || '分析请求失败'}`
      return
    }
    await streamAnalysisResponse(response)
  } catch (err: any) {
    if (err.name !== 'AbortError') {
      analysisContent.value = `**错误**: ${err.message || '分析失败'}`
    }
  } finally {
    isAnalyzing.value = false
    analysisController = null
  }
}

async function startTaskAnalysis() {
  if (!task.value || isTaskAnalyzing.value) return
  
  const hasPrompt = await checkDefaultPrompt('task')
  if (!hasPrompt) return
  
  isTaskAnalyzing.value = true
  analysisContent.value = ''
  analysisTitle.value = '任务分析'
  analysisDrawerOpen.value = true
  taskAnalysisProgress.value = 0
  taskAnalysisProgressText.value = '正在启动...'
  analysisController = new AbortController()

  try {
    const response = await analyzeTask(props.id, analysisController.signal)
    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: '分析请求失败' }))
      analysisContent.value = `**错误**: ${err.detail || '分析请求失败'}`
      return
    }
    await streamTaskAnalysisResponse(response)
  } catch (err: any) {
    if (err.name !== 'AbortError') {
      analysisContent.value = `**错误**: ${err.message || '分析失败'}`
    }
  } finally {
    isTaskAnalyzing.value = false
    analysisController = null
  }
}

function stopTaskAnalysis() {
  if (analysisController) {
    analysisController.abort()
    analysisController = null
  }
  isTaskAnalyzing.value = false
  isAnalyzing.value = false
}

async function streamAnalysisResponse(response: Response) {
  const reader = response.body?.getReader()
  if (!reader) {
    analysisContent.value = '**错误**: 无法读取响应流'
    return
  }

  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''

    for (const line of lines) {
      if (line.startsWith('data: ')) {
        try {
          const data = JSON.parse(line.slice(6))
          if (data.type === 'text') {
            analysisContent.value += data.content
          } else if (data.type === 'error') {
            analysisContent.value += `\n\n**错误**: ${data.content}`
          }
        } catch {}
      }
    }
  }
}

async function streamTaskAnalysisResponse(response: Response) {
  const reader = response.body?.getReader()
  if (!reader) {
    analysisContent.value = '**错误**: 无法读取响应流'
    return
  }

  const decoder = new TextDecoder()
  let buffer = ''
  let completedCases = 0
  let totalCases = 0

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''

    for (const line of lines) {
      if (line.startsWith('data: ')) {
        try {
          const data = JSON.parse(line.slice(6))
          if (data.type === 'progress') {
            taskAnalysisProgressText.value = data.content
            const match = data.content.match(/(\d+)/)
            if (match && data.content.includes('开始')) {
              totalCases = parseInt(match[1])
            }
          } else if (data.type === 'case_done') {
            completedCases++
            if (totalCases > 0) {
              taskAnalysisProgress.value = Math.round((completedCases / totalCases) * 90)
            }
            taskAnalysisProgressText.value = data.content
          } else if (data.type === 'text') {
            taskAnalysisProgress.value = 95
            analysisContent.value += data.content
          } else if (data.type === 'error') {
            analysisContent.value += `\n\n**错误**: ${data.content}`
          } else if (data.type === 'done') {
            taskAnalysisProgress.value = 100
          }
        } catch {}
      }
    }
  }
}

function closeAnalysisDrawer() {
  if (analysisController) {
    analysisController.abort()
    analysisController = null
  }
  isAnalyzing.value = false
  isTaskAnalyzing.value = false
  analysisDrawerOpen.value = false
}

const isRunning = computed(() => task.value?.status === 'running' || task.value?.status === 'pending')



const elapsedDuration = computed(() => {
  if (!task.value?.created_at) return '-'
  const start = new Date(task.value.created_at).getTime()
  const end = isRunning.value ? Date.now() : new Date(task.value.updated_at).getTime()
  const diff = Math.max(0, Math.floor((end - start) / 1000))
  const h = Math.floor(diff / 3600)
  const m = Math.floor((diff % 3600) / 60)
  const s = diff % 60
  if (h > 0) return `${h}h ${m}m ${s}s`
  if (m > 0) return `${m}m ${s}s`
  return `${s}s`
})

const batchPassCount = computed(() => batchCases.value.filter(c => c.status === 'PASS').length)
const batchFailCount = computed(() => batchCases.value.filter(c => c.status === 'FAIL').length)
const batchUnknownCount = computed(() => batchCases.value.filter(c => c.status === 'UNKNOWN').length)
const batchPendingCount = computed(() => batchCases.value.filter(c => c.status === 'pending' || c.status === 'running').length)

const selectedCaseData = computed(() => batchCases.value.find(c => c.exec_index === selectedCaseIndex.value))

const annotationTargetUuid = computed(() => selectedCaseData.value?.uuid || '')

const annotationTargetData = computed(() => selectedCaseData.value?.annotation)

const annotationTargetStatus = computed(() => selectedCaseData.value?.status)

const currentLog = computed(() => caseLog.value)

function statusText(status: string): string {
  const map: Record<string, string> = { pending: '等待执行', running: '正在执行', completed: '执行完成', cancelled: '用户取消', failed: '执行失败', interrupted: '已中断' }
  return map[status] || status
}

function statusType(status: string): string {
  const map: Record<string, string> = { pending: 'warning', running: 'primary', completed: 'success', cancelled: 'warning', failed: 'danger', interrupted: 'warning' }
  return map[status] || 'info'
}

function formatDate(iso: string): string {
  try {
    const d = new Date(iso)
    return `${d.getMonth() + 1}/${d.getDate()}`
  } catch { return iso }
}

function formatTimeOnly(iso: string): string {
  try {
    const d = new Date(iso)
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  } catch { return iso }
}

async function fetchTask() {
  try {
    const wasRunning = isRunning.value
    task.value = await getTask(props.id)
    if (isRunning.value) startPolling()
    else {
      stopPolling()
      if (wasRunning) {
        lastCaseCompleteSteps = 0
      }
    }

    await fetchBatchCases()
    if (!wasRunning || !isRunning.value) await fetchCaseData()
  } catch (err) { console.error('获取任务失败:', err) }
  finally { loading.value = false }
}

async function fetchBatchCases() {
  try {
    const cases = await getTaskCases(props.id)
    
    const prevSelectedIndex = selectedCaseIndex.value
    
    batchCases.value = cases
    
    if (cases.length > 0 && selectedCaseIndex.value === 0) {
      selectedCaseIndex.value = cases[0].exec_index
      await fetchCaseData()
    }
    
    const currentCase = cases.find(c => c.exec_index === prevSelectedIndex)
    lastSelectedCaseStatus = currentCase?.status || null
  } catch { batchCases.value = [] }
}

async function fetchCaseData() {
  if (!selectedCaseIndex.value) return
  await Promise.all([fetchCaseLog(), fetchCaseReportData(), fetchBatchCaseDebugStatus()])
}

async function fetchBatchCaseDebugStatus() {
  if (!selectedCaseIndex.value) return
  try {
    const res = await checkBatchCaseDebugSession(props.id, selectedCaseIndex.value)
    batchCaseHasDebugSession.value = res.has_session
  } catch { }
}

async function fetchCaseLog() {
  if (!selectedCaseIndex.value) return
  try {
    const newLog = await getTaskCaseLog(props.id, selectedCaseIndex.value)
    if (newLog) caseLog.value = newLog
  } catch { }
}

async function fetchCaseReportData() {
  if (!selectedCaseIndex.value) return
  try {
    const newData = await getTaskCaseReportData(props.id, selectedCaseIndex.value)
    if (newData?.events?.length) {
      caseReportData.value = newData
      lastCaseCompleteSteps = countCompleteSteps(caseReportData.value)
    }
  } catch { }
}

function selectCase(index: number) {
  selectedCaseIndex.value = index
  logDrawerOpen.value = false
  lastCaseCompleteSteps = 0
  lastSelectedCaseStatus = null
  fetchCaseData()
}

function selectCaseFromDropdown(index: number) {
  selectCase(index)
}

function onAnnotationSaved(annotation: CaseAnnotation) {
  const caseItem = batchCases.value.find(c => c.exec_index === selectedCaseIndex.value)
  if (caseItem) {
    caseItem.annotation = annotation
  }
}

const isMounted = ref(true)

function startPolling() {
  if (!pollTimer) pollTimer = setInterval(async () => {
    if (!isMounted.value) return
    await fetchTask()
    if (!isMounted.value) return
    if (selectedCaseIndex.value > 0) {
      await fetchCaseLog()
      if (!isMounted.value) return
      await fetchBatchCaseDebugStatus()
      if (!isMounted.value) return
      await fetchCaseReportDataSmart()
    }
  }, 3000)
}

async function fetchCaseReportDataSmart() {
  if (!selectedCaseIndex.value) return
  try {
    const newData = await getTaskCaseReportData(props.id, selectedCaseIndex.value)
    const newCount = countCompleteSteps(newData)
    const isDone = task.value?.status === 'completed' || task.value?.status === 'cancelled' || task.value?.status === 'failed'
    if (newCount > lastCaseCompleteSteps || isDone) {
      caseReportData.value = newData
      lastCaseCompleteSteps = newCount
    }
  } catch { }
}

function stopPolling() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null } }

function viewCaseReport() {
  if (!selectedCaseIndex.value) return
  window.open(getTaskCaseReportUrl(props.id, selectedCaseIndex.value), '_blank')
}

async function handleOpenCaseDir() {
  if (!selectedCaseIndex.value) return
  try { await openBatchCaseDir(props.id, selectedCaseIndex.value) } catch { Toast.error('打开目录失败') }
}

function goToCaseDebug() {
  if (!selectedCaseIndex.value) return
  router.push({
    name: 'debug-session',
    params: { taskId: props.id, execIndex: selectedCaseIndex.value },
  })
}

async function handleRerun() {
  if (!task.value) return
  try {
    const result = await createTask({
      task: task.value.task,
      task_name: task.value.task_name || '',
      cases: task.value.cases || undefined,
      source_plans: task.value.source_plans || [],
      source_cases: task.value.source_cases || [],
    })
    Toast.success('任务已重新提交')
    router.push({ name: 'task-detail', params: { id: result.task_id } })
  } catch (err) {
    console.error('重新执行失败:', err)
    Toast.error('重新执行失败')
  }
}

async function handleStop() {
  if (!task.value) return
  try { await confirm('确定要停止此任务吗？', '已执行的数据将被保留。') } catch { return }
  try {
    await cancelTask(props.id)
    Toast.success('任务已停止')
    await fetchTask()
  } catch (err) {
    console.error('停止任务失败:', err)
    Toast.error('停止任务失败')
  }
}

function handleResume() {
  if (!task.value || !batchCases.value.length) return
  // 默认选中第一个非 PASS 的用例
  const firstNonPass = batchCases.value.findIndex(c => c.status !== 'PASS')
  resumeStartIndex.value = firstNonPass >= 0 ? firstNonPass : 0
  resumeModalOpen.value = true
}

async function confirmResume() {
  resumeModalOpen.value = false
  try {
    const result = await resumeTask(props.id, resumeStartIndex.value)
    Toast.success(`任务已恢复，从第 ${result.start_index + 1} 个用例继续执行`)
    await fetchTask()
  } catch (err) {
    console.error('恢复任务失败:', err)
    Toast.error('恢复任务失败')
  }
}

async function handleDelete() {
  try { await confirm('确定要删除此任务吗？', '此操作不可撤销。') } catch { return }
  try { await deleteTask(props.id); router.push({ name: 'tasks' }) }
  catch (err) { console.error('删除失败:', err) }
}

function goBack() { router.push({ name: 'tasks' }) }

function viewComparisonReport() {
  if (task.value?.comparison_group_id) {
    router.push({ name: 'comparison-report', params: { groupId: task.value.comparison_group_id } })
  }
}

function resetState() {
  stopPolling()
  task.value = null
  loading.value = true
  batchCases.value = []
  selectedCaseIndex.value = 0
  caseLog.value = ''
  caseReportData.value = null
  lastCaseCompleteSteps = 0
  batchCaseHasDebugSession.value = false
  lastSelectedCaseStatus = null
  analysisContent.value = ''
  isAnalyzing.value = false
  isTaskAnalyzing.value = false
  logDrawerOpen.value = false
  analysisDrawerOpen.value = false
}

watch(() => props.id, () => {
  resetState()
  fetchTask()
})

on('case_completed', async (data) => {
  if (data.task_id === props.id) {
    await fetchBatchCases()
    if (selectedCaseData.value && data.exec_index === selectedCaseIndex.value) {
      fetchCaseData()
    }
  }
})



onMounted(() => {
  fetchTask()
})

onUnmounted(() => {
  isMounted.value = false
  stopPolling()
})
</script>

<style scoped>
.task-detail-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 20px 24px;
  box-sizing: border-box;
  overflow: hidden;
}

.nav-back-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  background: transparent;
  border: 1px solid var(--border-subtle);
  border-radius: 7px;
  cursor: pointer;
  color: var(--text-muted);
  font-size: 13px;
  font-weight: 500;
  transition: all 0.2s ease;
  flex-shrink: 0;
  white-space: nowrap;
}

.nav-back-btn:hover {
  color: var(--accent);
  border-color: var(--accent);
  background: var(--accent-soft);
}

.task-info-card {
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  overflow: hidden;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
  flex-shrink: 0;
  margin-bottom: 16px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 24px;
  border-bottom: 1px solid var(--border-subtle);
  background: linear-gradient(to bottom, var(--card-bg), color-mix(in srgb, var(--bg) 40%, var(--card-bg)));
  gap: 20px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: 1;
  min-width: 0;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-shrink: 0;
}

.header-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: nowrap;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.task-title {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 400px;
}

.task-desc {
  font-size: 14px;
  color: var(--text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 300px;
}

.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  background: var(--bg);
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  font-size: 13px;
  transition: all 0.2s;
}

.meta-chip-icon {
  padding: 6px 10px;
  color: var(--text-secondary);
}

.meta-chip-icon svg {
  color: var(--text-muted);
  flex-shrink: 0;
}

.meta-chip-highlight {
  background: var(--card-bg);
  border-color: color-mix(in srgb, var(--accent) 20%, var(--border-subtle));
}

.meta-chip:hover {
  border-color: color-mix(in srgb, var(--accent) 40%, transparent);
  box-shadow: 0 2px 8px rgba(79, 110, 247, 0.08);
}

.meta-divider {
  width: 1px;
  height: 24px;
  background: var(--border-subtle);
}

.meta-stats {
  display: flex;
  align-items: center;
  gap: 16px;
}

.stat-item {
  display: flex;
  align-items: center;
  gap: 4px;
}

.stat-num {
  font-size: 16px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.stat-label {
  font-size: 11px;
  color: var(--text-muted);
  font-weight: 500;
}

.stat-pass .stat-num { color: var(--success); }
.stat-fail .stat-num { color: var(--danger); }
.stat-unknown .stat-num { color: var(--warning); }
.stat-pending .stat-num { color: var(--text-muted); }

.meta-k {
  color: var(--text-muted);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.3px;
  white-space: nowrap;
}

.meta-v {
  color: var(--text-primary);
  font-size: 13px;
}

.meta-v-bold {
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.exec-section {
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
}

.loading-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 100px 32px;
  color: var(--text-muted);
  gap: 12px;
}
.loading-state p { font-size: 15px; margin: 0; }

.icon-spin {
  animation: spin 1s linear infinite;
}
@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.action-row {
  display: grid;
  grid-template-columns: repeat(3, 110px);
  gap: 8px;
  justify-content: end;
}

.action-row .ui-btn {
  width: 100%;
  justify-content: center;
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

.resume-hint {
  margin: 0;
  font-size: 13px;
  color: var(--text-secondary);
}
.resume-case-list {
  max-height: 320px;
  overflow-y: auto;
  border: 1px solid var(--border);
  border-radius: 6px;
}
.resume-case-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  cursor: pointer;
  border-bottom: 1px solid var(--border-light, rgba(0,0,0,0.04));
  transition: background 0.15s;
}
.resume-case-item:last-child {
  border-bottom: none;
}
.resume-case-item:hover {
  background: var(--bg-hover, rgba(0,0,0,0.02));
}
.resume-case-item.resume-case-selected {
  background: rgba(59, 130, 246, 0.08);
  border-left: 3px solid var(--accent);
  padding-left: 9px;
}
.resume-case-index {
  font-size: 12px;
  color: var(--text-secondary);
  font-family: monospace;
  min-width: 28px;
}
.resume-case-name {
  flex: 1;
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.prompt-missing-content {
  padding: 8px 0;
  line-height: 1.6;
  color: var(--text-primary);
}
.prompt-missing-content p {
  margin: 0 0 8px 0;
}
.prompt-missing-content p:last-child {
  margin-bottom: 0;
}
</style>
