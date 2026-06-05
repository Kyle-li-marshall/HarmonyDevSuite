import { ref, onUnmounted } from 'vue'

export interface ProgressEvent {
  type: string
  step: number
  data: Record<string, any>
  timestamp: number
}

const MAX_RETRIES = 5
const RETRY_DELAY_MS = 2000

export function useTaskProgressStream(taskId: string) {
  const events = ref<ProgressEvent[]>([])
  const currentStep = ref(0)
  const isStreaming = ref(false)
  const streamFailed = ref(false)
  const error = ref<string | null>(null)
  const latestThinking = ref('')
  const latestToolCall = ref<{ name: string; args: Record<string, any> } | null>(null)
  const latestScreenshot = ref<string | null>(null)

  let abortController: AbortController | null = null
  let retryTimer: ReturnType<typeof setTimeout> | null = null
  let retryCount = 0

  async function connectStream() {
    abortController = new AbortController()

    const response = await fetch(`/api/tasks/${taskId}/stream`, {
      method: 'POST',
      signal: abortController.signal,
    })

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}: ${response.statusText}`)
    }

    const reader = response.body?.getReader()
    if (!reader) {
      throw new Error('No response body')
    }

    retryCount = 0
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
            const event: ProgressEvent = JSON.parse(line.slice(6))
            events.value.push(event)
            currentStep.value = event.step

            if (event.type === 'thinking' && event.data.content) {
              latestThinking.value = event.data.content
            } else if (event.type === 'tool_call') {
              latestToolCall.value = {
                name: event.data.tool_name,
                args: event.data.arguments || {},
              }
            }
            
            if (event.data.screenshot_path) {
              latestScreenshot.value = event.data.screenshot_path
            }
            
            if (event.type === 'task_complete' || event.type === 'task_error') {
              isStreaming.value = false
            }
          } catch (e) {
            console.warn('Failed to parse SSE event:', line)
          }
        }
      }
    }
  }

  function scheduleRetry() {
    if (retryCount >= MAX_RETRIES) {
      streamFailed.value = true
      isStreaming.value = false
      return
    }
    retryCount++
    retryTimer = setTimeout(() => {
      retryTimer = null
      startStream()
    }, RETRY_DELAY_MS)
  }

  async function startStream() {
    if (isStreaming.value || streamFailed.value) return

    isStreaming.value = true
    error.value = null

    try {
      await connectStream()
    } catch (e: any) {
      if (e.name === 'AbortError') {
        isStreaming.value = false
        return
      }
      error.value = e.message || 'Stream failed'
      scheduleRetry()
      return
    } finally {
      if (!streamFailed.value) {
        isStreaming.value = false
      }
    }
  }

  function stopStream() {
    if (retryTimer) {
      clearTimeout(retryTimer)
      retryTimer = null
    }
    if (abortController) {
      abortController.abort()
      abortController = null
    }
    isStreaming.value = false
    streamFailed.value = false
    retryCount = 0
  }

  function clearEvents() {
    events.value = []
  }

  onUnmounted(() => {
    stopStream()
  })

  return {
    events,
    currentStep,
    isStreaming,
    streamFailed,
    error,
    latestThinking,
    latestToolCall,
    latestScreenshot,
    startStream,
    stopStream,
    clearEvents,
  }
}
