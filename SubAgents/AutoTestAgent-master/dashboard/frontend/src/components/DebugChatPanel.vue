<template>
  <div class="debug-chat-panel">
    <div v-if="loading" class="loading-state">
      <IconLoading :size="32" class="icon-spin" />
      <p>{{ loadingText }}</p>
    </div>

    <template v-else-if="sessionStatus">
      <div v-if="!sessionStatus.has_session" class="no-session">
        <p>该任务没有保存调试会话文件</p>
      </div>

      <template v-else>
        <div ref="chatContainer" class="chat-container">
          <template v-for="(turn, idx) in groupedTurns" :key="idx">
            <div v-if="turn.role === 'user'" class="message message-user">
              <div class="message-bubble">
                <div class="message-content" v-html="renderMarkdown(turn.content || '')"></div>
              </div>
            </div>
            <div v-else class="message message-assistant">
              <div class="message-bubble">
                <div v-if="turn.reasoning" class="reasoning-block">
                  <details open>
                    <summary>思考过程</summary>
                    <div class="reasoning-content" v-html="renderMarkdown(turn.reasoning)"></div>
                  </details>
                </div>
                <div v-if="turn.content" class="message-content" v-html="renderMarkdown(turn.content || '')"></div>
                <div v-for="(tool, ti) in turn.tools" :key="ti" class="tool-call-block">
                  <div class="tool-call-header">
                    <span class="tool-call-name">{{ tool.name }}</span>
                    <span class="tool-call-args">{{ formatToolArgs(tool.arguments) }}</span>
                  </div>
                  <div v-if="tool.result" class="tool-call-result">
                    <pre>{{ tool.result }}</pre>
                  </div>
                </div>
              </div>
            </div>
          </template>
          <div v-if="isStreaming" class="message message-assistant">
            <div class="message-bubble">
              <div v-if="streamingReasoning" class="reasoning-block">
                <details open>
                  <summary>思考中...</summary>
                  <div class="reasoning-content">{{ streamingReasoning }}</div>
                </details>
              </div>
              <div v-if="streamingText" class="message-content" v-html="renderMarkdownPartial(streamingText)"></div>
              <div v-for="(tool, ti) in streamingTools" :key="ti" class="tool-call-block">
                <div class="tool-call-header">
                  <span class="tool-call-name">{{ tool.name }}</span>
                  <span class="tool-call-args">{{ formatToolArgs(tool.arguments) }}</span>
                </div>
                <div v-if="tool.result" class="tool-call-result">
                  <pre>{{ tool.result }}</pre>
                </div>
              </div>
              <div v-if="!streamingReasoning && !streamingText && streamingTools.length === 0" class="typing-indicator">
                <span></span><span></span><span></span>
              </div>
            </div>
          </div>
        </div>

        <div class="input-area">
          <div class="input-wrapper">
            <input
              v-model="inputMessage"
              @keyup.enter="sendMessage"
              :disabled="isStreaming || !sessionStatus.active"
              placeholder="输入消息..."
              class="chat-input"
            />
            <button
              @click="sendMessage"
              :disabled="isStreaming || !sessionStatus.active || !inputMessage.trim()"
              class="send-btn"
            >
              发送
            </button>
          </div>
        </div>
      </template>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, nextTick } from 'vue'
import { IconLoading } from '@/ui'
import { marked } from 'marked'

interface ToolInfo {
  name: string
  arguments: Record<string, unknown>
  result?: string
}

interface RawMessage {
  role: string
  content?: string
  name?: string
  arguments?: Record<string, unknown>
}

interface DisplayTurn {
  role: 'user' | 'assistant'
  content?: string
  reasoning?: string
  tools?: ToolInfo[]
}

interface ApiFunctions {
  checkSession: () => Promise<{ has_session: boolean; active: boolean }>
  startSession: () => Promise<{ status: string }>
  getHistory: () => Promise<{ history: RawMessage[] }>
  getChatUrl: () => string
  stopSession: () => Promise<{ status: string }>
}

const props = defineProps<{
  api: ApiFunctions
}>()

const loading = ref(true)
const loadingText = ref('正在初始化...')
const sessionStatus = ref<{ has_session: boolean; active: boolean } | null>(null)
const messages = ref<RawMessage[]>([])
const inputMessage = ref('')
const isStreaming = ref(false)
const streamingReasoning = ref('')
const streamingText = ref('')
const streamingTools = ref<ToolInfo[]>([])
const chatContainer = ref<HTMLElement | null>(null)

const groupedTurns = computed<DisplayTurn[]>(() => {
  const turns: DisplayTurn[] = []
  let currentAssistant: DisplayTurn | null = null

  for (const msg of messages.value) {
    if (msg.role === 'user') {
      currentAssistant = null
      turns.push({ role: 'user', content: msg.content })
    } else if (msg.role === 'reasoning') {
      currentAssistant = { role: 'assistant', reasoning: msg.content, content: '', tools: [] }
      turns.push(currentAssistant)
    } else if (msg.role === 'assistant') {
      if (currentAssistant) {
        currentAssistant.content = msg.content
      } else {
        currentAssistant = { role: 'assistant', content: msg.content, tools: [] }
        turns.push(currentAssistant)
      }
    } else if (msg.role === 'tool_call') {
      if (!currentAssistant) {
        currentAssistant = { role: 'assistant', tools: [] }
        turns.push(currentAssistant)
      }
      if (!currentAssistant.tools) currentAssistant.tools = []
      currentAssistant.tools.push({
        name: msg.name || '',
        arguments: msg.arguments || {},
      })
    } else if (msg.role === 'tool_result') {
      if (currentAssistant?.tools && currentAssistant.tools.length > 0) {
        const lastTool = currentAssistant.tools[currentAssistant.tools.length - 1]
        lastTool.result = msg.content
      }
    }
  }
  return turns
})

function formatToolArgs(args: Record<string, unknown>): string {
  if (!args || Object.keys(args).length === 0) return ''
  return Object.entries(args)
    .map(([k, v]) => `${k}: ${typeof v === 'string' ? v : JSON.stringify(v)}`)
    .join(', ')
}

function renderMarkdown(text: string): string {
  if (!text) return ''
  return marked.parse(text, { async: false }) as string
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

async function init() {
  loading.value = true
  messages.value = []
  try {
    const status = await props.api.checkSession()
    sessionStatus.value = status

    if (status.has_session && !status.active) {
      loadingText.value = '正在启动调试会话...'
      await props.api.startSession()
      sessionStatus.value = { ...status, active: true }
    }

    if (sessionStatus.value?.active) {
      const history = await props.api.getHistory()
      messages.value = history.history
      scrollToBottom()
    }
  } catch (err: any) {
    console.error('Init failed:', err)
    sessionStatus.value = { has_session: false, active: false }
  } finally {
    loading.value = false
  }
}

async function sendMessage() {
  const msg = inputMessage.value.trim()
  if (!msg || isStreaming.value || !sessionStatus.value?.active) return

  messages.value.push({ role: 'user', content: msg })
  inputMessage.value = ''
  isStreaming.value = true
  streamingReasoning.value = ''
  streamingText.value = ''
  streamingTools.value = []
  scrollToBottom()

  try {
    const url = props.api.getChatUrl()
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: msg }),
    })

    if (!response.body) {
      throw new Error('Response body is empty')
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
        if (!line.startsWith('data: ')) continue
        try {
          const data = JSON.parse(line.slice(6))
          handleStreamEvent(data)
        } catch {}
      }
    }

    finalizeStream()
  } catch (err: any) {
    messages.value.push({ role: 'assistant', content: `错误: ${err.message}` })
    isStreaming.value = false
  }
  scrollToBottom()
}

function handleStreamEvent(data: { type: string; content?: string; name?: string; arguments?: Record<string, unknown> }) {
  switch (data.type) {
    case 'reasoning_start':
      break
    case 'reasoning':
      streamingReasoning.value += data.content || ''
      scrollToBottom()
      break
    case 'reasoning_end':
      break
    case 'response_start':
      break
    case 'text':
      streamingText.value += data.content || ''
      scrollToBottom()
      break
    case 'tool_call':
      streamingTools.value.push({
        name: data.name || '',
        arguments: data.arguments || {},
      })
      scrollToBottom()
      break
    case 'tool_result':
      if (streamingTools.value.length > 0) {
        streamingTools.value[streamingTools.value.length - 1].result = data.content
      }
      scrollToBottom()
      break
    case 'done':
      finalizeStream()
      break
    case 'error':
      streamingText.value += `\n\n错误: ${data.content}`
      finalizeStream()
      break
  }
}

function finalizeStream() {
  if (streamingReasoning.value || streamingText.value || streamingTools.value.length > 0) {
    const turn: RawMessage[] = []
    if (streamingReasoning.value) {
      turn.push({ role: 'reasoning', content: streamingReasoning.value })
    }
    if (streamingText.value) {
      turn.push({ role: 'assistant', content: streamingText.value })
    }
    for (const tool of streamingTools.value) {
      turn.push({ role: 'tool_call', name: tool.name, arguments: tool.arguments })
      if (tool.result) {
        turn.push({ role: 'tool_result', content: tool.result })
      }
    }
    messages.value.push(...turn)
  }
  streamingReasoning.value = ''
  streamingText.value = ''
  streamingTools.value = []
  isStreaming.value = false
  scrollToBottom()
}

async function handleStop() {
  try {
    await props.api.stopSession()
    sessionStatus.value = sessionStatus.value ? { ...sessionStatus.value, active: false } : null
  } catch (err) {
    console.error('Stop failed:', err)
  }
}

defineExpose({ handleStop })

onMounted(() => init())
</script>

<style scoped>
.debug-chat-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.loading-state {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
}

.loading-state .icon-spin {
  font-size: 32px;
  margin-bottom: 12px;
}

.no-session {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  gap: 16px;
}

.chat-container {
  flex: 1;
  overflow-y: auto;
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.message {
  display: flex;
  max-width: 90%;
}

.message-user {
  align-self: flex-end;
  max-width: 80%;
}

.message-assistant {
  align-self: flex-start;
}

.message-bubble {
  padding: 12px 16px;
  border-radius: 12px;
  line-height: 1.6;
}

.message-user .message-bubble {
  background: var(--accent);
  color: #fff;
  border-bottom-right-radius: 4px;
}

.message-assistant .message-bubble {
  background: var(--card-bg);
  color: var(--text-primary);
  border: 1px solid var(--border-subtle);
  border-bottom-left-radius: 4px;
}

.message-content {
  font-size: 15px;
  word-break: break-word;
}

.message-content :deep(p) {
  margin: 0 0 8px 0;
}

.message-content :deep(p:last-child) {
  margin-bottom: 0;
}

.message-content :deep(pre) {
  background: #1e293b;
  color: #e2e8f0;
  padding: 12px;
  border-radius: 8px;
  overflow-x: auto;
  font-size: 13px;
}

.message-content :deep(code) {
  font-size: 13px;
}

.reasoning-block {
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  overflow: hidden;
  margin-bottom: 8px;
}

.reasoning-block summary {
  padding: 8px 12px;
  font-size: 13px;
  color: var(--text-muted);
  cursor: pointer;
  background: var(--bg);
}

.reasoning-content {
  padding: 12px;
  font-size: 14px;
  color: var(--text-muted);
  line-height: 1.6;
  white-space: pre-wrap;
}

.tool-call-block {
  margin-top: 8px;
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  overflow: hidden;
  font-size: 13px;
}

.tool-call-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: var(--bg);
  border-bottom: 1px solid var(--border-subtle);
}

.tool-call-name {
  font-weight: 600;
  color: var(--accent);
  font-family: monospace;
}

.tool-call-args {
  color: var(--text-muted);
  font-family: monospace;
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tool-call-result {
  padding: 8px 12px;
}

.tool-call-result pre {
  margin: 0;
  font-size: 12px;
  color: var(--text-muted);
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 200px;
  overflow-y: auto;
}

.typing-indicator {
  display: flex;
  gap: 4px;
  padding: 4px 0;
}

.typing-indicator span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-muted);
  animation: typing 1.4s infinite ease-in-out;
}

.typing-indicator span:nth-child(2) {
  animation-delay: 0.2s;
}

.typing-indicator span:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes typing {
  0%, 80%, 100% { transform: scale(0.6); opacity: 0.4; }
  40% { transform: scale(1); opacity: 1; }
}

.input-area {
  padding: 16px 24px;
  background: var(--card-bg);
  border-top: 1px solid var(--border-subtle);
  flex-shrink: 0;
}

.input-wrapper {
  display: flex;
  gap: 8px;
}

.chat-input {
  flex: 1;
  padding: 10px 16px;
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  font-size: 15px;
  outline: none;
  background: var(--bg);
  color: var(--text-primary);
}

.chat-input:focus {
  border-color: var(--accent);
}

.chat-input:disabled {
  opacity: 0.5;
}

.send-btn {
  padding: 10px 20px;
  background: var(--accent);
  color: #fff;
  border: none;
  border-radius: 8px;
  font-size: 15px;
  font-weight: 500;
  cursor: pointer;
  transition: opacity 0.2s;
}

.send-btn:hover:not(:disabled) {
  opacity: 0.9;
}

.send-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
