<template>
  <div class="sv">
    <div v-if="loading" class="sv-loading">
      <div class="sv-loading-spinner"></div>
      <span class="sv-loading-text">{{ loadingText }}</span>
    </div>

    <div v-else-if="error" class="sv-error">
      <div class="sv-error-icon">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
      </div>
      <span class="sv-error-text">{{ error }}</span>
    </div>

    <div v-else-if="items.length === 0 && !isStreaming" class="sv-empty">
      <div class="sv-empty-icon">
        <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
      </div>
      <span class="sv-empty-text">暂无会话记录</span>
      <span class="sv-empty-hint">调试会话在任务执行后自动生成</span>
    </div>

    <template v-else>
      <div class="sv-body">
        <aside class="sv-timeline">
          <div class="sv-timeline-title">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
            <span>执行轨迹</span>
            <span class="sv-timeline-count">{{ timelineSteps.length }}</span>
          </div>
          <div class="sv-timeline-list">
            <div
              v-for="(step, idx) in timelineSteps"
              :key="idx"
              :class="['sv-step', { 'sv-step--active': activeStep === step.stepNumber }]"
              @click="scrollToStep(step.itemId, step.stepNumber)"
            >
              <div class="sv-step-line">
                <div class="sv-step-dot"></div>
                <div v-if="idx < timelineSteps.length - 1" class="sv-step-connector"></div>
              </div>
              <div class="sv-step-body">
                <span class="sv-step-num">{{ String(step.stepNumber).padStart(2, '0') }}</span>
                <span class="sv-step-label">{{ step.logDescription || step.toolName }}</span>
              </div>
            </div>
          </div>
        </aside>

        <div ref="chatContainer" class="sv-chat" @scroll="onChatScroll">
          <!-- TASK-3: 加载更多历史消息按钮 -->
          <div v-if="hasMore" class="sv-load-more">
            <button
              @click="loadMore"
              :disabled="loadingMore"
              class="sv-load-more-btn"
            >
              <span v-if="loadingMore" class="sv-load-more-spinner"></span>
              <span>{{ loadingMore ? '加载中...' : '加载更多历史消息' }}</span>
            </button>
          </div>

          <template v-for="(item, idx) in items" :key="idx">
            <div v-if="item.type === 'user'" class="sv-msg sv-msg--user">
              <div class="sv-bubble sv-bubble--user">
                <div class="sv-content" v-html="renderMarkdown(item.content || '')"></div>
              </div>
            </div>

            <div v-else-if="item.type === 'assistant'" :id="`step-${item.stepNumber}`" class="sv-msg sv-msg--ai">
              <div class="sv-bubble sv-bubble--ai">
                <div v-if="item.reasoning" class="sv-reasoning">
                  <details open>
                    <summary class="sv-reasoning-toggle">
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/></svg>
                      <span>思考过程</span>
                    </summary>
                    <div class="sv-reasoning-body" v-html="renderMarkdown(item.reasoning)"></div>
                  </details>
                </div>
                <div v-if="item.content" class="sv-content" v-html="renderMarkdown(item.content || '')"></div>
                <div v-for="(tool, ti) in item.tools" :key="ti" class="sv-tool">
                  <div class="sv-tool-head">
                    <span class="sv-tool-icon">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>
                    </span>
                    <span class="sv-tool-name">{{ tool.name }}</span>
                    <span class="sv-tool-args">{{ formatToolArgs(tool.arguments) }}</span>
                  </div>
                  <div v-if="tool.result" class="sv-tool-result">
                    <pre>{{ tool.result }}</pre>
                  </div>
                </div>
              </div>
            </div>

            <!-- TASK-4: 截图加载状态改用 screenshotLoadedMap 管理 -->
            <div v-else-if="item.type === 'screenshot'" class="sv-msg sv-msg--screen">
              <div class="sv-screen-frame">
                <img
                  v-show="screenshotLoadedMap.get(item.stepNumber || 0)"
                  :src="item.screenshotUrl"
                  :alt="`步骤 ${item.stepNumber}`"
                  class="sv-screen-img"
                  @load="screenshotLoadedMap.set(item.stepNumber || 0, true)"
                  @error="screenshotLoadedMap.set(item.stepNumber || 0, false)"
                />
              </div>
            </div>
          </template>

          <div v-if="isStreaming" class="sv-msg sv-msg--ai">
            <div class="sv-bubble sv-bubble--ai sv-bubble--streaming">
              <div v-if="streamingReasoning" class="sv-reasoning">
                <details open>
                  <summary class="sv-reasoning-toggle">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/></svg>
                    <span>思考中</span>
                    <span class="sv-reasoning-pulse"></span>
                  </summary>
                  <div class="sv-reasoning-body">{{ streamingReasoning }}</div>
                </details>
              </div>
              <div v-if="streamingText" class="sv-content" v-html="renderMarkdownPartial(streamingText)"></div>
              <div v-for="(tool, ti) in streamingTools" :key="ti" class="sv-tool">
                <div class="sv-tool-head">
                  <span class="sv-tool-icon">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>
                  </span>
                  <span class="sv-tool-name">{{ tool.name }}</span>
                  <span class="sv-tool-args">{{ formatToolArgs(tool.arguments) }}</span>
                </div>
                <div v-if="tool.result" class="sv-tool-result">
                  <pre>{{ tool.result }}</pre>
                </div>
              </div>
              <div v-if="!streamingReasoning && !streamingText && streamingTools.length === 0" class="sv-typing">
                <span></span><span></span><span></span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- TASK-1: 解耦输入区域显示条件，不再依赖 sessionActive，改用 historyLoaded -->
      <!-- 解决 Blocker #1：v-if="sessionActive" 导致 startSession 耗时 6-38 秒期间输入区域不显示 -->
      <div v-if="historyLoaded" class="sv-input">
        <div v-if="sessionStarting" class="sv-session-starting">
          <div class="sv-session-starting-spinner"></div>
          <span>正在初始化调试会话...</span>
        </div>
        <div v-else class="sv-input-wrap">
          <input
            v-model="inputMessage"
            @keyup.enter="sendMessage"
            :disabled="isStreaming"
            placeholder="输入消息继续对话..."
            class="sv-input-field"
          />
          <button
            @click="sendMessage"
            :disabled="isStreaming || !inputMessage.trim()"
            class="sv-send"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>
          </button>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
// TASK-1: 移除 onMounted（不再在 onMounted 中重复调用 checkSessionStatus）
// TASK-4: 移除 reactive（items computed 中不再使用 reactive 包装）
import { ref, computed, watch, nextTick } from 'vue'
import { IconLoading, IconWarning } from '@/ui'
import { marked } from 'marked'
import { getTaskSessionHistory, readSessionFile } from '@/api'
import type { SessionHistoryMessage } from '@/api'

interface ToolInfo {
  name: string
  arguments: Record<string, unknown>
  result?: string
}

interface DisplayItem {
  type: 'user' | 'assistant' | 'screenshot'
  content?: string
  reasoning?: string
  tools?: ToolInfo[]
  screenshotUrl?: string
  screenshotLoaded?: boolean
  stepNumber?: number
}

interface TimelineStep {
  stepNumber: number
  toolName: string
  logDescription?: string
  itemId: string
  isActive: boolean
}

const props = defineProps<{
  taskId?: string
  execIndex?: number
  dbPath?: string
}>()

const loading = ref(false)
const loadingText = ref('正在加载...')
const error = ref<string | null>(null)
const messages = ref<SessionHistoryMessage[]>([])
const chatContainer = ref<HTMLElement | null>(null)

const sessionActive = ref(false)
// TASK-1: historyLoaded 控制输入区域显示，与 sessionActive 解耦
// 历史加载完成即可显示输入框，无需等待 startSession 完成
const historyLoaded = ref(false)
// TASK-1: 控制会话初始化提示
const sessionStarting = ref(false)
const inputMessage = ref('')
const isStreaming = ref(false)
const streamingReasoning = ref('')
const streamingText = ref('')
const streamingTools = ref<ToolInfo[]>([])
const activeStep = ref(-1)

// TASK-3 (RC-5 修复): 分页状态
const PAGE_SIZE = 50
const currentOffset = ref(0)
const hasMore = ref(false)
const loadingMore = ref(false)

// TASK-4 (RC-6 修复): 截图加载状态提取到独立的响应式 Map
// 避免在 computed 中使用 reactive() 包装每个 DisplayItem，减少响应式开销
const screenshotLoadedMap = ref<Map<number, boolean>>(new Map())

// load() 竞态保护：每次 load() 调用递增 loadId，
// await 返回后检查 loadId 是否仍为当前值，不是则丢弃过期结果
let loadId = 0

// TASK-4 (RC-6 修复): Markdown 渲染结果缓存
// 避免每次 computed 重新计算时对所有消息重复调用 marked.parse
const markdownCache = new Map<string, string>()
const MARKDOWN_CACHE_MAX = 200

function getCachedMarkdown(text: string): string {
  if (!text) return ''
  const cached = markdownCache.get(text)
  if (cached !== undefined) return cached
  const normalized = text.replace(/\n{2,}/g, '\n')
  const result = marked.parse(normalized, { async: false }) as string
  // 缓存上限控制：超过上限时清除一半旧条目
  if (markdownCache.size >= MARKDOWN_CACHE_MAX) {
    const keys = Array.from(markdownCache.keys())
    for (let i = 0; i < keys.length / 2; i++) {
      markdownCache.delete(keys[i])
    }
  }
  markdownCache.set(text, result)
  return result
}

const items = computed<DisplayItem[]>(() => {
  const result: DisplayItem[] = []
  let pendingReasoning: string | undefined
  let pendingContent: string | undefined
  let pendingTools: Array<{ name: string; args: Record<string, unknown>; result?: string }> = []
  let stepCounter = 0

  function flushAssistant() {
    if (pendingReasoning || pendingContent || pendingTools.length > 0) {
      // TASK-4: 移除 reactive() 包装，使用普通对象减少响应式开销
      result.push({
        type: 'assistant',
        reasoning: pendingReasoning,
        content: pendingContent,
        tools: pendingTools.map(t => ({ name: t.name, arguments: t.args, result: t.result })),
        stepNumber: stepCounter,
      })
      pendingReasoning = undefined
      pendingContent = undefined
      pendingTools = []
    }
  }

  for (const msg of messages.value) {
    if (msg.role === 'user') {
      flushAssistant()
      // TASK-4: 移除 reactive() 包装
      result.push({ type: 'user', content: msg.content })
    } else if (msg.role === 'reasoning') {
      if (pendingReasoning || pendingContent || pendingTools.length > 0) {
        flushAssistant()
      }
      stepCounter++
      if (props.taskId && props.execIndex) {
        // TASK-4: 截图加载状态从 screenshotLoadedMap 读取，而非 reactive 属性
        result.push({
          type: 'screenshot',
          screenshotUrl: `/api/tasks/${props.taskId}/cases/${props.execIndex}/screenshot/${stepCounter}`,
          screenshotLoaded: screenshotLoadedMap.value.get(stepCounter) ?? false,
          stepNumber: stepCounter,
        })
      }
      pendingReasoning = msg.content
    } else if (msg.role === 'assistant') {
      pendingContent = msg.content
    } else if (msg.role === 'tool_call') {
      pendingTools.push({
        name: msg.name || '',
        args: msg.arguments || {},
        result: undefined,
      })
    } else if (msg.role === 'tool_result') {
      if (pendingTools.length > 0) {
        pendingTools[pendingTools.length - 1].result = msg.content
      }
    }
  }
  flushAssistant()
  return result
})

const timelineSteps = computed<TimelineStep[]>(() => {
  return items.value
    .filter(item => item.type === 'assistant' && item.tools && item.tools.length > 0)
    .map((item, idx) => {
      const firstTool = item.tools![0]
      const logDesc = typeof firstTool.arguments?.log === 'string' ? firstTool.arguments.log : undefined
      return {
        stepNumber: item.stepNumber || idx + 1,
        toolName: firstTool.name,
        logDescription: logDesc,
        itemId: `step-${item.stepNumber}`,
        isActive: false,
      }
    })
})

function scrollToStep(itemId: string, stepNumber: number) {
  const el = document.getElementById(itemId)
  if (el && chatContainer.value) {
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    activeStep.value = stepNumber
  }
}

function onChatScroll() {
  if (!chatContainer.value) return
  const container = chatContainer.value
  const steps = container.querySelectorAll('[id^="step-"]')
  let closest: { id: string; dist: number } | null = null
  const containerTop = container.getBoundingClientRect().top + container.clientHeight * 0.3

  steps.forEach(el => {
    const rect = el.getBoundingClientRect()
    const dist = Math.abs(rect.top - containerTop)
    if (!closest || dist < closest.dist) {
      closest = { id: el.id, dist }
    }
  })

  if (closest) {
    const num = parseInt((closest as { id: string }).id.replace('step-', ''))
    if (!isNaN(num)) activeStep.value = num
  }
}

function formatToolArgs(args: Record<string, unknown>): string {
  if (!args || Object.keys(args).length === 0) return ''
  const filtered = Object.entries(args).filter(([k]) => k !== 'log')
  if (filtered.length === 0) return ''
  return filtered
    .map(([k, v]) => `${k}: ${typeof v === 'string' ? v : JSON.stringify(v)}`)
    .join(', ')
}

// TASK-4 (RC-6 修复): renderMarkdown 使用缓存，避免重复解析相同内容
function renderMarkdown(text: string): string {
  return getCachedMarkdown(text)
}

function renderMarkdownPartial(text: string): string {
  if (!text) return ''
  const lines = text.split('\n')
  const completeLines = lines.slice(0, -1)
  return marked.parse(completeLines.join('\n'), { async: false }) as string
}

function scrollToBottom() {
  nextTick(() => {
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight
    }
  })
}

async function checkSessionStatus() {
  if (!props.taskId || !props.execIndex) {
    sessionActive.value = false
    return
  }
  try {
    const res = await fetch(`/api/tasks/${props.taskId}/cases/${props.execIndex}/debug/session`)
    const data = await res.json()
    sessionActive.value = data.active
  } catch {
    sessionActive.value = false
  }
}

async function startSession() {
  if (!props.taskId || !props.execIndex) return
  try {
    await fetch(`/api/tasks/${props.taskId}/cases/${props.execIndex}/debug/start`, { method: 'POST' })
    sessionActive.value = true
  } catch (err) {
    console.error('Failed to start session:', err)
  }
}

// TASK-1: 增强 sendMessage，发送前自动启动未激活的会话
// 解决场景：用户在 startSession 后台初始化完成前就输入消息并发送
async function sendMessage() {
  const msg = inputMessage.value.trim()
  if (!msg || isStreaming.value || !props.taskId || !props.execIndex) return

  // TASK-1: 如果会话未激活，先启动会话再发送消息
  if (!sessionActive.value) {
    sessionStarting.value = true
    try {
      await startSession()
    } catch (err) {
      console.error('启动会话失败:', err)
      sessionStarting.value = false
      return
    }
    sessionStarting.value = false
  }

  messages.value.push({ role: 'user', content: msg })
  inputMessage.value = ''
  isStreaming.value = true
  streamingReasoning.value = ''
  streamingText.value = ''
  streamingTools.value = []
  scrollToBottom()

  try {
    const url = `/api/tasks/${props.taskId}/cases/${props.execIndex}/debug/chat`
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: msg }),
    })

    if (!response.body) {
      throw new Error('No response body')
    }

    const reader = response.body.getReader()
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
            handleStreamEvent(data)
          } catch {}
        }
      }
    }
  } catch (err) {
    console.error('Chat error:', err)
  } finally {
    isStreaming.value = false
    streamingReasoning.value = ''
    streamingText.value = ''
    streamingTools.value = []
    scrollToBottom()
  }
}

function handleStreamEvent(data: any) {
  const { type, content, name, arguments: args } = data

  if (type === 'reasoning') {
    streamingReasoning.value += content || ''
  } else if (type === 'reasoning_end') {
    if (streamingReasoning.value) {
      messages.value.push({ role: 'reasoning', content: streamingReasoning.value })
    }
    streamingReasoning.value = ''
  } else if (type === 'text') {
    streamingText.value += content || ''
  } else if (type === 'response_start') {
  } else if (type === 'tool_call') {
    streamingTools.value.push({
      name: name || '',
      arguments: args || {},
    })
    messages.value.push({ role: 'tool_call', name, arguments: args })
  } else if (type === 'tool_result') {
    if (streamingTools.value.length > 0) {
      streamingTools.value[streamingTools.value.length - 1].result = content
    }
    messages.value.push({ role: 'tool_result', content })
  } else if (type === 'done') {
    if (streamingText.value) {
      messages.value.push({ role: 'assistant', content: streamingText.value })
    }
  }
  scrollToBottom()
}

// TASK-1: 重写 load() 函数
// 核心优化：使用 Promise.allSettled 并行执行历史加载和会话状态检查
// 消除串行等待导致的延迟（原串行方式需等待 history 完成后才发起 checkSession）
// TASK-3: 集成分页，首次加载 limit=PAGE_SIZE 条消息
async function load() {
  // 递增 loadId，用于竞态保护：快速切换用例时丢弃过期请求的结果
  const thisLoadId = ++loadId

  loading.value = true
  error.value = null
  messages.value = []
  // TASK-1: 重置 historyLoaded，确保输入区域在加载期间隐藏
  historyLoaded.value = false
  // TASK-3: 重置分页状态
  currentOffset.value = 0
  hasMore.value = false

  try {
    if (props.dbPath) {
      // dbPath 模式：直接读取文件，无需检查会话状态
      loadingText.value = '正在读取会话文件...'
      const result = await readSessionFile(props.dbPath, PAGE_SIZE, 0)
      // 竞态检查：如果在 await 期间 props 又变了，丢弃本次结果
      if (thisLoadId !== loadId) return
      const history = Array.isArray(result?.history) ? result.history : []
      messages.value = history
      // TASK-3: 如果返回的消息数等于 PAGE_SIZE，可能还有更多
      hasMore.value = history.length >= PAGE_SIZE
      historyLoaded.value = true
    } else if (props.taskId) {
      loadingText.value = '正在加载调试会话...'

      // TASK-1 (RC-1 修复): 用 Promise.allSettled 并行执行两个请求
      // 原代码先 await getTaskSessionHistory 再 await checkSessionStatus，串行导致总延迟 = 两者之和
      // TASK-3: 传递分页参数
      const [historyResult, sessionResult] = await Promise.allSettled([
        getTaskSessionHistory(props.taskId, props.execIndex, PAGE_SIZE, 0),
        props.execIndex != null
          ? fetch(`/api/tasks/${props.taskId}/cases/${props.execIndex}/debug/session`).then(r => r.json())
          : Promise.resolve({ active: false }),
      ])

      // 竞态检查：如果在 await 期间 props 又变了，丢弃本次结果
      if (thisLoadId !== loadId) return

      // 处理历史消息结果
      if (historyResult.status === 'fulfilled') {
        const result = historyResult.value
        const history = Array.isArray(result?.history) ? result.history : []
        messages.value = history
        // TASK-3: 判断是否有更多消息
        hasMore.value = history.length >= PAGE_SIZE
      } else {
        const err = historyResult.reason
        const detail = err?.response?.data?.detail || err?.message || '加载失败'
        if (detail.includes('Session file not found') || detail.includes('not found')) {
          error.value = '该任务没有调试会话记录'
        } else {
          error.value = detail
        }
        messages.value = []
      }

      // 处理会话状态结果（RC-2 修复：不再重复调用 checkSessionStatus）
      if (sessionResult.status === 'fulfilled') {
        sessionActive.value = sessionResult.value?.active ?? false
      } else {
        sessionActive.value = false
      }

      // 历史加载完成，立即显示输入区域（不等 startSession）
      historyLoaded.value = true

      // TASK-1 (RC-4 缓解): 如果会话未激活，在后台异步启动，不阻塞 UI
      if (!sessionActive.value && props.execIndex != null) {
        // 不 await，让 startSession 在后台执行
        startSessionInBackground()
      }
    } else {
      loading.value = false
      return
    }
  } catch (err: any) {
    // 竞态检查：异常处理时也需要验证
    if (thisLoadId !== loadId) return
    const detail = err.response?.data?.detail || err.message || '加载失败'
    if (detail.includes('Session file not found') || detail.includes('not found')) {
      error.value = '该任务没有调试会话记录'
    } else {
      error.value = detail
    }
    messages.value = []
  } finally {
    // 竞态检查：finally 中也需要验证，避免过期的 loading=false 覆盖新请求的状态
    if (thisLoadId !== loadId) return
    loading.value = false
    scrollToBottom()
  }
}

// TASK-1: 后台启动调试会话，不阻塞 UI 渲染
async function startSessionInBackground() {
  sessionStarting.value = true
  try {
    await startSession()
  } catch (err) {
    console.error('后台启动会话失败:', err)
  } finally {
    sessionStarting.value = false
  }
}

// TASK-3 (RC-5 修复): 加载更多历史消息
// 向前加载更早的消息，插入到消息列表头部
async function loadMore() {
  if (loadingMore.value || !hasMore.value) return
  loadingMore.value = true

  try {
    const newOffset = currentOffset.value + PAGE_SIZE
    let result: { history: SessionHistoryMessage[] }

    if (props.dbPath) {
      result = await readSessionFile(props.dbPath, PAGE_SIZE, newOffset)
    } else if (props.taskId) {
      result = await getTaskSessionHistory(props.taskId, props.execIndex, PAGE_SIZE, newOffset)
    } else {
      return
    }

    const olderMessages = Array.isArray(result?.history) ? result.history : []
    if (olderMessages.length > 0) {
      // 将更早的消息插入到列表头部
      messages.value = [...olderMessages, ...messages.value]
      currentOffset.value = newOffset
      // 如果返回的消息数少于 PAGE_SIZE，说明没有更多了
      hasMore.value = olderMessages.length >= PAGE_SIZE
    } else {
      hasMore.value = false
    }
  } catch (err) {
    console.error('加载更多历史消息失败:', err)
  } finally {
    loadingMore.value = false
  }
}

watch(
  () => [props.taskId, props.execIndex, props.dbPath],
  () => load(),
  { immediate: true }
)

// TASK-1 (RC-2 修复): 移除 onMounted 中的 checkSessionStatus + startSession 调用
// 原代码在 onMounted 中重复调用了 checkSessionStatus（load() 中已经调用一次）
// 并且在 onMounted 中同步 await startSession，阻塞了组件渲染
</script>

<style scoped>
.sv {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--bg);
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
}

/* ── States ── */
.sv-loading, .sv-error, .sv-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
}

.sv-loading-spinner {
  width: 28px;
  height: 28px;
  border: 2.5px solid var(--border-subtle);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: sv-spin 0.8s linear infinite;
}

.sv-loading-text { font-size: 13px; color: var(--text-muted); }

.sv-error-icon { color: var(--danger, #ef4444); }
.sv-error-text { font-size: 14px; color: var(--danger, #ef4444); font-weight: 500; }

.sv-empty-icon { color: var(--text-muted); opacity: 0.4; }
.sv-empty-text { font-size: 15px; color: var(--text-primary); font-weight: 500; }
.sv-empty-hint { font-size: 13px; color: var(--text-muted); }

@keyframes sv-spin { to { transform: rotate(360deg); } }

/* ── Body ── */
.sv-body {
  flex: 1;
  display: flex;
  min-height: 0;
  overflow: hidden;
}

/* ── Timeline ── */
.sv-timeline {
  width: 220px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  background: var(--card-bg);
  border-right: 1px solid var(--border-subtle);
}

.sv-timeline-title {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 14px 16px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--text-muted);
  border-bottom: 1px solid var(--border-subtle);
}

.sv-timeline-count {
  margin-left: auto;
  background: var(--border-subtle);
  color: var(--text-muted);
  font-size: 11px;
  font-weight: 600;
  padding: 1px 7px;
  border-radius: 10px;
}

.sv-timeline-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px 0;
}

.sv-step {
  display: flex;
  gap: 0;
  cursor: pointer;
  transition: background 0.15s;
}

.sv-step:hover { background: color-mix(in srgb, var(--accent) 4%, transparent); }
.sv-step--active { background: color-mix(in srgb, var(--accent) 8%, transparent); }

.sv-step-line {
  width: 40px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding-top: 12px;
}

.sv-step-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--border-subtle);
  flex-shrink: 0;
  transition: all 0.2s;
  position: relative;
  z-index: 1;
}

.sv-step--active .sv-step-dot {
  background: var(--accent);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 20%, transparent);
}

.sv-step-connector {
  width: 1.5px;
  flex: 1;
  background: var(--border-subtle);
  margin: 4px 0;
}

.sv-step--active .sv-step-connector {
  background: color-mix(in srgb, var(--accent) 30%, transparent);
}

.sv-step-body {
  flex: 1;
  min-width: 0;
  padding: 8px 12px 12px 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sv-step-num {
  font-size: 10px;
  font-weight: 700;
  font-family: 'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
  color: var(--text-muted);
  letter-spacing: 0.05em;
}

.sv-step--active .sv-step-num { color: var(--accent); }

.sv-step-label {
  font-size: 12px;
  color: var(--text-secondary, var(--text-primary));
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

/* ── Chat ── */
.sv-chat {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.sv-msg { display: flex; }

.sv-msg--user { align-self: flex-end; max-width: 65%; }
.sv-msg--ai { align-self: flex-start; max-width: 80%; }
.sv-msg--screen { align-self: flex-end; max-width: 150px; }

/* ── Bubbles ── */
.sv-bubble {
  padding: 12px 16px;
  border-radius: 14px;
  line-height: 1.65;
  font-size: 14px;
}

.sv-bubble--user {
  background: linear-gradient(135deg, #4f6ef7, #6366f1);
  color: #fff;
  border-bottom-right-radius: 4px;
  box-shadow: 0 2px 8px rgba(79, 110, 247, 0.2);
}

.sv-bubble--user .sv-content :deep(p) { color: #fff; }

.sv-bubble--ai {
  background: var(--card-bg);
  color: var(--text-primary);
  border: 1px solid var(--border-subtle);
  border-bottom-left-radius: 4px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.04);
}

.sv-bubble--streaming {
  border-color: color-mix(in srgb, var(--accent) 30%, var(--border-subtle));
}

/* ── Content ── */
.sv-content { font-size: 14px; word-break: break-word; }

.sv-content :deep(p) { margin: 0 0 6px 0; }
.sv-content :deep(p:last-child) { margin-bottom: 0; }

.sv-content :deep(pre) {
  background: #0f172a;
  color: #e2e8f0;
  padding: 10px 14px;
  border-radius: 8px;
  overflow-x: auto;
  font-size: 12.5px;
  font-family: 'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
  margin: 6px 0;
}

.sv-content :deep(code) {
  font-size: 12.5px;
  font-family: 'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
  background: color-mix(in srgb, var(--text-muted) 10%, transparent);
  padding: 1px 5px;
  border-radius: 4px;
}

.sv-content :deep(pre code) {
  background: none;
  padding: 0;
}

/* ── Screenshot ── */
.sv-screen-frame {
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid rgba(6, 182, 212, 0.2);
  box-shadow: 0 2px 12px rgba(6, 182, 212, 0.1);
  background: #000;
}

.sv-screen-img {
  display: block;
  width: 100%;
  object-fit: contain;
}

/* ── Reasoning ── */
.sv-reasoning {
  margin-bottom: 8px;
  border: 1px solid rgba(245, 158, 11, 0.15);
  border-radius: 8px;
  overflow: hidden;
  background: rgba(245, 158, 11, 0.04);
}

.sv-reasoning-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  font-size: 12px;
  font-weight: 600;
  color: #d97706;
  cursor: pointer;
  user-select: none;
  list-style: none;
}

.sv-reasoning-toggle::-webkit-details-marker { display: none; }

.sv-reasoning-toggle svg { flex-shrink: 0; opacity: 0.7; }

.sv-reasoning-pulse {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #f59e0b;
  animation: sv-pulse 1.5s ease-in-out infinite;
  margin-left: auto;
}

@keyframes sv-pulse {
  0%, 100% { opacity: 0.3; }
  50% { opacity: 1; }
}

.sv-reasoning-body {
  padding: 0 12px 10px;
  font-size: 13px;
  color: var(--text-muted);
  line-height: 1.6;
}

.sv-reasoning-body :deep(p) { margin: 0 0 4px 0; }
.sv-reasoning-body :deep(p:last-child) { margin-bottom: 0; }

/* ── Tool calls ── */
.sv-tool {
  margin-top: 8px;
  border: 1px solid rgba(16, 185, 129, 0.15);
  border-radius: 8px;
  overflow: hidden;
  font-size: 12.5px;
}

.sv-tool-head {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 10px;
  background: rgba(16, 185, 129, 0.06);
  border-bottom: 1px solid rgba(16, 185, 129, 0.15);
}

.sv-tool-icon {
  color: #10b981;
  flex-shrink: 0;
  display: flex;
}

.sv-tool-name {
  font-weight: 600;
  color: #059669;
  font-family: 'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
  font-size: 12px;
}

.sv-tool-args {
  color: var(--text-muted);
  font-family: 'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sv-tool-result { padding: 6px 10px; }

.sv-tool-result pre {
  margin: 0;
  font-size: 11.5px;
  font-family: 'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
  color: var(--text-muted);
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 160px;
  overflow-y: auto;
  line-height: 1.5;
}

/* ── Typing ── */
.sv-typing {
  display: flex;
  gap: 4px;
  padding: 6px 0;
}

.sv-typing span {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #6366f1;
  animation: sv-typing 1.4s infinite;
}

.sv-typing span:nth-child(2) { animation-delay: 0.2s; }
.sv-typing span:nth-child(3) { animation-delay: 0.4s; }

@keyframes sv-typing {
  0%, 60%, 100% { opacity: 0.2; transform: scale(0.8); }
  30% { opacity: 1; transform: scale(1); }
}

/* ── Input ── */
.sv-input {
  padding: 12px 24px;
  background: var(--card-bg);
  border-top: 1px solid var(--border-subtle);
}

/* TASK-1: 会话初始化中的提示样式 */
.sv-session-starting {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 8px 0;
  font-size: 13px;
  color: var(--text-muted);
}

.sv-session-starting-spinner {
  width: 16px;
  height: 16px;
  border: 2px solid var(--border-subtle);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: sv-spin 0.8s linear infinite;
}

.sv-input-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
  background: var(--bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  padding: 4px 4px 4px 16px;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.sv-input-wrap:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 12%, transparent);
}

.sv-input-field {
  flex: 1;
  border: none;
  outline: none;
  background: transparent;
  font-size: 14px;
  color: var(--text-primary);
  font-family: inherit;
}

.sv-input-field::placeholder { color: var(--text-muted); }
.sv-input-field:disabled { opacity: 0.5; }

.sv-send {
  width: 36px;
  height: 36px;
  border: none;
  border-radius: 8px;
  background: linear-gradient(135deg, #4f6ef7, #6366f1);
  color: #fff;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: opacity 0.15s, transform 0.1s, box-shadow 0.15s;
}

.sv-send:hover:not(:disabled) {
  opacity: 0.9;
  transform: scale(1.02);
  box-shadow: 0 2px 12px rgba(79, 110, 247, 0.3);
}
.sv-send:active:not(:disabled) { transform: scale(0.96); }
.sv-send:disabled { opacity: 0.4; cursor: not-allowed; }

/* TASK-3: 加载更多按钮样式 */
.sv-load-more {
  display: flex;
  justify-content: center;
  padding: 8px 0 12px;
}

.sv-load-more-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 16px;
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  background: var(--card-bg);
  color: var(--text-muted);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
}

.sv-load-more-btn:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--accent);
}

.sv-load-more-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.sv-load-more-spinner {
  width: 12px;
  height: 12px;
  border: 1.5px solid var(--border-subtle);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: sv-spin 0.8s linear infinite;
}

/* ── Scrollbar ── */
.sv-chat::-webkit-scrollbar,
.sv-timeline-list::-webkit-scrollbar {
  width: 5px;
}

.sv-chat::-webkit-scrollbar-track,
.sv-timeline-list::-webkit-scrollbar-track {
  background: transparent;
}

.sv-chat::-webkit-scrollbar-thumb,
.sv-timeline-list::-webkit-scrollbar-thumb {
  background: color-mix(in srgb, var(--text-muted) 25%, transparent);
  border-radius: 3px;
}

.sv-chat::-webkit-scrollbar-thumb:hover,
.sv-timeline-list::-webkit-scrollbar-thumb:hover {
  background: color-mix(in srgb, var(--text-muted) 40%, transparent);
}
</style>
