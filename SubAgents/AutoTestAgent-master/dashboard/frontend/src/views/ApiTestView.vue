<template>
  <div class="api-test-page">
    <header class="page-header">
      <button class="back-btn" @click="goBack">
        <span class="back-icon">←</span>
        返回任务详情
      </button>
      <h1 class="page-title">API 测试</h1>
      <div v-if="caseInfo" class="case-info-bar">
        <span :class="['case-status-badge', `case-status-${caseInfo.status}`]">{{ caseInfo.status }}</span>
        <span class="case-info-name" :title="caseInfo.case_name">{{ caseInfo.case_name }}</span>
      </div>
      <div class="page-meta">
        <span v-if="taskId">任务: {{ taskId }}</span>
        <span v-if="execIndex != null">用例: #{{ execIndex }}</span>
      </div>
    </header>

    <div class="main-content">
      <div v-if="loading" class="loading-state">
        <IconLoading :size="32" />
        <span>加载中...</span>
      </div>
      <div v-else-if="records.length === 0" class="empty-state">
        <p>暂无 API 录制记录</p>
        <p class="empty-hint">此用例执行时未启用 API 录制</p>
      </div>
      <template v-else>
        <aside class="record-sidebar">
          <div class="sidebar-title">录制记录 ({{ enrichedRecords.length }})</div>
          <div class="record-list">
            <div
              v-for="record in enrichedRecords"
              :key="record.id"
              :class="['record-item', { 'record-item-active': selectedRecord?.id === record.id }]"
              @click="selectRecord(record)"
            >
              <div class="record-item-top">
                <span class="record-id">#{{ record.id }}</span>
                <span v-if="getRecordStepName(record)" class="record-step-name">{{ getRecordStepName(record) }}</span>
                <span :class="['stream-badge', { 'is-stream': record.is_stream }]">
                  {{ record.is_stream ? 'Stream' : 'Sync' }}
                </span>
              </div>
              <div class="record-item-meta">
                <span class="record-model">{{ record.model }}</span>
              </div>
              <div class="record-item-stats">
                <span>{{ record.duration_ms }}ms</span>
                <span v-if="record.total_tokens">{{ record.total_tokens }} tok</span>
                <span v-if="record.error" class="record-error">Error</span>
              </div>
            </div>
          </div>
        </aside>

        <main v-if="selectedRecord" class="detail-area">
          <div class="detail-info-bar">
            <div v-if="tokenInfo" class="detail-token-bar">
              <span class="token-item"><span class="token-label">Prompt</span> {{ tokenInfo.prompt }}</span>
              <span class="token-item"><span class="token-label">Completion</span> {{ tokenInfo.completion }}</span>
              <span class="token-item"><span class="token-label">Total</span> {{ tokenInfo.total }}</span>
              <span class="token-item"><span class="token-label">耗时</span> {{ selectedRecord.duration_ms }}ms</span>
              <span class="token-item"><span class="token-label">模型</span> {{ selectedRecord.model }}</span>
            </div>
            <div v-if="selectedRecord.step_number != null" class="detail-step-link">
              <button class="step-nav-btn" @click="navigateToStep(selectedRecord.step_number)">
                → 查看步骤 {{ stepNameMap.get(selectedRecord.step_number) || `Step ${selectedRecord.step_number}` }} 详情
              </button>
            </div>
            <div v-else class="detail-step-na">未关联步骤</div>
          </div>
          <div class="detail-split">
            <div class="detail-panel detail-panel-left">
              <div class="panel-header">
                <span class="panel-title">Request</span>
                <div class="panel-tabs">
                  <button
                    :class="['panel-tab', { 'panel-tab-active': requestView === 'messages' }]"
                    @click="requestView = 'messages'"
                  >Messages</button>
                  <button
                    :class="['panel-tab', { 'panel-tab-active': requestView === 'raw' }]"
                    @click="requestView = 'raw'"
                  >Raw</button>
                </div>
              </div>
              <div class="panel-content">
                <template v-if="requestView === 'messages'">
                  <div v-for="(msg, i) in parsedMessages" :key="i" class="msg-card" :class="`msg-card-${msg.role}`">
                    <div class="msg-head" @click="toggleMessage(i)">
                      <span class="msg-role-tag">{{ msg.role }}</span>
                      <span v-if="msg.textContent" class="msg-length">{{ msg.textContent.length }} chars</span>
                      <span v-if="msg.images && msg.images.length > 0" class="msg-img-count">{{ msg.images.length }} img</span>
                      <span class="msg-collapse-arrow">{{ collapsedMessages[i] ? '▸' : '▾' }}</span>
                    </div>
                    <div v-show="!collapsedMessages[i]" class="msg-body">
                      <template v-if="msg.images && msg.images.length > 0">
                        <div v-for="(img, j) in msg.images" :key="j" class="message-image">
                          <img :src="img" alt="截图" />
                        </div>
                      </template>
                      <pre v-if="msg.textContent" class="msg-text">{{ msg.textContent }}</pre>
                    </div>
                  </div>
                  <div v-if="parsedMessages.length === 0" class="panel-empty">无消息内容</div>
                </template>
                <template v-else>
                  <pre class="json-viewer">{{ requestJson }}</pre>
                </template>
              </div>
            </div>

            <div class="detail-panel detail-panel-right">
              <div class="panel-header">
                <span class="panel-title">
                  Response
                  <span v-if="selectedRecord.response_truncated" class="truncated-badge">Truncated</span>
                </span>
                <div class="panel-tabs">
                  <button
                    :class="['panel-tab', { 'panel-tab-active': responseView === 'content' }]"
                    @click="responseView = 'content'"
                  >Content</button>
                  <button
                    :class="['panel-tab', { 'panel-tab-active': responseView === 'raw' }]"
                    @click="responseView = 'raw'"
                  >Raw</button>
                </div>
              </div>
              <div class="panel-content">
                <template v-if="responseView === 'content'">
                  <div v-if="selectedRecord.error" class="msg-card msg-card-error">
                    <div class="msg-head">
                      <span class="msg-role-tag">Error</span>
                    </div>
                    <div class="msg-body">
                      <pre class="msg-text">{{ selectedRecord.error }}</pre>
                    </div>
                  </div>
                  <template v-for="(choice, i) in parsedChoices" :key="i">
                    <div v-if="choice.content" class="msg-card msg-card-assistant">
                      <div class="msg-head">
                        <span class="msg-role-tag">Assistant {{ i }}</span>
                        <span v-if="choice.finish_reason" class="msg-finish-reason">{{ choice.finish_reason }}</span>
                      </div>
                      <div class="msg-body">
                        <pre class="msg-text">{{ choice.content }}</pre>
                      </div>
                    </div>
                    <div v-for="(tc, j) in choice.toolCalls" :key="`${i}-${j}`" class="msg-card msg-card-tool">
                      <div class="msg-head">
                        <span class="msg-role-tag">{{ tc.function?.name || 'unknown' }}</span>
                        <span class="tool-call-id">{{ tc.id }}</span>
                      </div>
                      <div class="msg-body">
                        <pre class="msg-text tool-call-args">{{ formatToolArguments(tc.function?.arguments) }}</pre>
                      </div>
                    </div>
                  </template>
                  <div v-if="parsedStreamContent" class="msg-card msg-card-stream">
                    <div class="msg-head">
                      <span class="msg-role-tag">Stream</span>
                    </div>
                    <div class="msg-body">
                      <pre class="msg-text">{{ parsedStreamContent }}</pre>
                    </div>
                  </div>
                  <div v-if="!selectedRecord.error && parsedChoices.length === 0 && !parsedStreamContent" class="panel-empty">无响应内容</div>
                </template>
                <template v-else>
                  <pre class="json-viewer">{{ responseJson }}</pre>
                </template>
              </div>
            </div>
          </div>
        </main>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { IconLoading } from '@/ui'
import { getApiRecords, getApiRecordDetail, getTaskCases, getTaskCaseReportData } from '@/api'
import { buildStepNameMap } from '@/utils/stepUtils'
import type { ApiRecordSummary, ApiRecordDetail, BatchCaseResult, ReportData } from '@/types'

const route = useRoute()
const router = useRouter()

const taskId = computed(() => route.query.taskId as string || '')
// 当 URL 无 execIndex 参数时返回 null，而非 0（避免 execIndex=0 被视为无效）
const execIndex = computed<number | null>(() => {
  const raw = route.query.execIndex as string | undefined
  if (raw == null || raw === '') return null
  const parsed = parseInt(raw)
  return isNaN(parsed) ? null : parsed
})
const loading = ref(false)
const records = ref<ApiRecordSummary[]>([])
const selectedRecord = ref<ApiRecordDetail | null>(null)
const caseInfo = ref<BatchCaseResult | null>(null)
const reportData = ref<ReportData | null>(null)
const requestView = ref<'messages' | 'raw'>('messages')
const responseView = ref<'content' | 'raw'>('content')
const collapsedMessages = ref<boolean[]>([])

const stepNameMap = computed(() => {
  const events = reportData.value?.events || []
  const testSteps = caseInfo.value?.test_steps
  return buildStepNameMap(events, testSteps)
})

const enrichedRecords = computed(() => {
  const stepTokens = reportData.value?.step_tokens
  if (!stepTokens || stepTokens.length === 0) return records.value

  return records.value.map(r => {
    if (r.step_number != null) return r
    const rTime = new Date(r.timestamp).getTime()
    let bestStep: number | null = null
    let bestDiff = Infinity
    for (const st of stepTokens) {
      const diff = Math.abs(new Date(st.timestamp).getTime() - rTime)
      if (diff < bestDiff && diff < 2000) {
        bestDiff = diff
        bestStep = st.step
      }
    }
    if (bestStep == null) return r
    return { ...r, step_number: bestStep }
  })
})

function getRecordStepName(record: ApiRecordSummary): string {
  if (record.step_number == null) return ''
  return stepNameMap.value.get(record.step_number) || `Step ${record.step_number}`
}

const requestJson = computed(() => {
  if (!selectedRecord.value) return ''
  return JSON.stringify(selectedRecord.value.request_params, null, 2)
})

const responseJson = computed(() => {
  if (!selectedRecord.value) return ''
  return JSON.stringify(selectedRecord.value.response_data, null, 2)
})

const parsedMessages = computed(() => {
  if (!selectedRecord.value) return []
  const params = selectedRecord.value.request_params
  const messages = params?.messages || []
  return messages.map((msg: any) => {
    const images: string[] = []
    let textContent = ''

    if (typeof msg.content === 'string') {
      if (msg.content.startsWith('data:image')) {
        images.push(msg.content)
      } else {
        textContent = msg.content
      }
    } else if (Array.isArray(msg.content)) {
      const textParts: string[] = []
      msg.content.forEach((part: any) => {
        if (part.type === 'text') {
          if (part.text && part.text.startsWith('data:image')) {
            images.push(part.text)
          } else {
            textParts.push(part.text || '')
          }
        } else if (part.type === 'input_image') {
          const url = part.image_url?.url || ''
          if (url) images.push(url)
        } else if (part.type === 'image_url') {
          const url = part.image_url?.url || part.url || ''
          if (url) images.push(url)
        } else {
          textParts.push(JSON.stringify(part))
        }
      })
      textContent = textParts.join('\n')
    } else {
      textContent = JSON.stringify(msg.content, null, 2)
    }
    return { role: msg.role || 'unknown', textContent, images }
  })
})

const parsedChoices = computed(() => {
  if (!selectedRecord.value) return []
  const data = selectedRecord.value.response_data
  if (data?._stream) return []
  const choices = data?.choices || []
  return choices.map((choice: any) => {
    const toolCalls = choice?.message?.tool_calls || []
    return {
      content: choice?.message?.content || '',
      finish_reason: choice?.finish_reason || '',
      toolCalls: toolCalls.map((tc: any) => ({
        id: tc.id,
        function: tc.function,
      })),
    }
  })
})

const parsedStreamContent = computed(() => {
  if (!selectedRecord.value) return ''
  const data = selectedRecord.value.response_data
  return data?._stream || ''
})

const tokenInfo = computed(() => {
  if (!selectedRecord.value) return null
  const r = selectedRecord.value
  if (!r.prompt_tokens && !r.completion_tokens && !r.total_tokens) return null
  return {
    prompt: r.prompt_tokens ?? '-',
    completion: r.completion_tokens ?? '-',
    total: r.total_tokens ?? '-',
  }
})

function formatToolArguments(args: string | object | undefined): string {
  if (!args) return ''
  if (typeof args === 'string') {
    try {
      return JSON.stringify(JSON.parse(args), null, 2)
    } catch {
      return args
    }
  }
  return JSON.stringify(args, null, 2)
}

function toggleMessage(index: number) {
  collapsedMessages.value[index] = !collapsedMessages.value[index]
}

function goBack() {
  if (taskId.value) {
    const currentStep = selectedRecord.value?.step_number
    router.push({
      name: 'task-detail',
      params: { id: taskId.value },
      query: currentStep != null ? { stepNumber: currentStep } : undefined,
    })
  } else {
    router.back()
  }
}

function navigateToStep(step: number) {
  router.push({
    name: 'task-detail',
    params: { id: taskId.value },
    query: { execIndex: execIndex.value, stepNumber: step },
  })
}

onMounted(async () => {
  const initialStep = history.state?.stepNumber
  await Promise.all([fetchRecords(), fetchCaseInfo(), fetchReportData()])
  if (enrichedRecords.value.length > 0) {
    if (initialStep != null) {
      const match = enrichedRecords.value.find(r => r.step_number === initialStep)
      if (match) {
        selectRecord(match)
        return
      }
    }
    selectRecord(enrichedRecords.value[0])
  }
})

async function fetchRecords() {
  if (!taskId.value || execIndex.value == null) return
  loading.value = true
  try {
    const result = await getApiRecords(taskId.value, execIndex.value, { page_size: 100 })
    records.value = result.records
  } catch (e) {
    console.error('Failed to fetch API records:', e)
    records.value = []
  } finally {
    loading.value = false
  }
}

async function fetchCaseInfo() {
  if (!taskId.value || execIndex.value == null) return
  try {
    const cases = await getTaskCases(taskId.value)
    caseInfo.value = cases.find(c => c.exec_index === execIndex.value) || null
  } catch (e) {
    console.error('Failed to fetch case info:', e)
  }
}

async function fetchReportData() {
  if (!taskId.value || execIndex.value == null) return
  try {
    reportData.value = await getTaskCaseReportData(taskId.value, execIndex.value)
  } catch (e) {
    console.error('Failed to fetch report data:', e)
  }
}

async function selectRecord(record: ApiRecordSummary) {
  try {
    selectedRecord.value = await getApiRecordDetail(taskId.value, execIndex.value, record.id)
    requestView.value = 'messages'
    responseView.value = 'content'
    collapsedMessages.value = []
  } catch (e) {
    console.error('Failed to fetch API record detail:', e)
  }
}
</script>

<style scoped>
.api-test-page {
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--bg);
}

.page-header {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--card-bg);
  flex-shrink: 0;
}
.back-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}
.back-btn:hover {
  background: var(--hover-bg);
  color: var(--text-primary);
}
.back-icon {
  font-size: 16px;
}
.page-title {
  font-size: 18px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0;
}
.case-info-bar {
  display: flex;
  align-items: center;
  gap: 8px;
}
.case-status-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 600;
}
.case-status-PASS {
  background: rgba(16, 185, 129, 0.1);
  color: #10b981;
}
.case-status-FAIL {
  background: rgba(207, 34, 46, 0.1);
  color: #cf2230;
}
.case-status-UNKNOWN {
  background: rgba(245, 158, 11, 0.1);
  color: #f59e0b;
}
.case-status-pending,
.case-status-running {
  background: var(--hover-bg);
  color: var(--text-muted);
}
.case-info-name {
  font-size: 14px;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 200px;
}
.page-meta {
  display: flex;
  gap: 12px;
  font-size: 13px;
  color: var(--text-muted);
  margin-left: auto;
}

.main-content {
  flex: 1;
  display: flex;
  min-height: 0;
}

.loading-state,
.empty-state {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: var(--text-muted);
}
.empty-hint {
  font-size: 13px;
  opacity: 0.7;
}

.record-sidebar {
  width: 280px;
  flex-shrink: 0;
  border-right: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  background: var(--card-bg);
}
.sidebar-title {
  padding: 12px 16px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
  border-bottom: 1px solid var(--border-subtle);
}
.record-list {
  flex: 1;
  overflow-y: auto;
}
.record-item {
  padding: 10px 16px;
  cursor: pointer;
  border-bottom: 1px solid var(--border-subtle);
  transition: background 0.15s;
}
.record-item:hover {
  background: var(--hover-bg);
}
.record-item-active {
  background: var(--accent-soft);
}
.record-item-top {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
}
.record-id {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}
.record-step-name {
  font-size: 13px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 180px;
}
.record-item-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--text-muted);
  margin-bottom: 2px;
}
.record-model {
  font-weight: 500;
  color: var(--text-primary);
}
.record-item-stats {
  display: flex;
  gap: 8px;
  font-size: 11px;
  color: var(--text-muted);
}
.record-error {
  color: var(--danger);
  font-weight: 500;
}
.stream-badge {
  font-size: 10px;
  padding: 1px 5px;
  border-radius: 6px;
  background: var(--hover-bg);
  color: var(--text-muted);
}
.stream-badge.is-stream {
  background: rgba(16, 185, 129, 0.1);
  color: #10b981;
}

.detail-area {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
  min-width: 0;
}

.detail-info-bar {
  display: flex;
  align-items: center;
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
  background: var(--card-bg);
}

.detail-token-bar {
  display: flex;
  align-items: center;
  gap: 20px;
  padding: 8px 16px;
  font-family: var(--font-sans);
  font-size: 13px;
  color: var(--text-primary);
  flex: 1;
}
.token-item {
  display: flex;
  align-items: center;
  gap: 6px;
}
.token-label {
  font-size: 11px;
  color: var(--text-muted);
  font-family: var(--font-sans);
}

.detail-step-link {
  padding: 8px 16px;
  flex-shrink: 0;
}
.step-nav-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 12px;
  border: 1px solid var(--accent);
  border-radius: 6px;
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
}
.step-nav-btn:hover {
  background: color-mix(in srgb, var(--accent) 15%, var(--accent-soft));
}
.detail-step-na {
  padding: 8px 16px;
  font-size: 12px;
  color: var(--text-muted);
  flex-shrink: 0;
}

.detail-split {
  flex: 1;
  display: flex;
  min-height: 0;
}

.detail-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
  min-width: 0;
}
.detail-panel-left {
  border-right: 1px solid var(--border-subtle);
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
  background: var(--card-bg);
}
.panel-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  display: flex;
  align-items: center;
  gap: 6px;
}
.panel-tabs {
  display: flex;
  gap: 2px;
  background: var(--hover-bg);
  border-radius: 6px;
  padding: 2px;
}
.panel-tab {
  padding: 4px 12px;
  font-size: 12px;
  font-weight: 500;
  border: none;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  border-radius: 4px;
  transition: all 0.15s;
}
.panel-tab:hover {
  color: var(--text-primary);
}
.panel-tab-active {
  background: var(--card-bg);
  color: var(--accent);
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08);
}

.panel-content {
  flex: 1;
  overflow: auto;
  padding: 16px;
  background: var(--bg);
}

.panel-empty {
  color: var(--text-muted);
  font-size: 13px;
  padding: 20px 0;
  text-align: center;
}

.msg-card {
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  margin-bottom: 12px;
  overflow: hidden;
}
.msg-card:last-child {
  margin-bottom: 0;
}
.msg-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--border-subtle);
  cursor: pointer;
  user-select: none;
  font-family: var(--font-sans);
}
.msg-role-tag {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-primary);
  font-family: var(--font-sans);
}
.msg-length,
.msg-img-count {
  font-size: 11px;
  color: var(--text-muted);
}
.msg-collapse-arrow {
  font-size: 12px;
  color: var(--text-muted);
  margin-left: auto;
}
.msg-body {
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.msg-text {
  font-family: var(--font-sans);
  font-size: 13px;
  line-height: 1.6;
  color: var(--text-primary);
  white-space: pre-wrap;
  word-break: break-word;
  margin: 0;
}
.msg-finish-reason {
  font-size: 11px;
  padding: 2px 6px;
  border-radius: 4px;
  background: var(--hover-bg);
  color: var(--text-muted);
}

.msg-card-system .msg-head { background: rgba(99, 102, 241, 0.08); }
.msg-card-user .msg-head { background: rgba(16, 185, 129, 0.08); }
.msg-card-assistant .msg-head { background: rgba(245, 158, 11, 0.08); }
.msg-card-tool .msg-head { background: rgba(139, 92, 246, 0.08); }
.msg-card-error .msg-head { background: rgba(207, 34, 46, 0.08); }
.msg-card-stream .msg-head { background: rgba(79, 110, 247, 0.08); }

.message-image {
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid var(--border-subtle);
}
.message-image img {
  display: block;
  max-width: 320px;
  max-height: 240px;
  object-fit: contain;
  border-radius: 8px;
}
.tool-call-id {
  font-size: 11px;
  color: var(--text-muted);
}

.truncated-badge {
  font-size: 10px;
  padding: 1px 5px;
  border-radius: 6px;
  background: rgba(245, 158, 11, 0.1);
  color: #f59e0b;
}

.json-viewer {
  font-family: var(--font-mono);
  font-size: 13px;
  line-height: 1.6;
  color: var(--text-primary);
  white-space: pre-wrap;
  word-break: break-all;
  margin: 0;
}
</style>
