import { ref, type Ref } from 'vue'
import { getSessionToken, SESSION_HEADER } from '../api/session'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  events: Record<string, unknown>[]
  timestamp: number
  streaming: boolean
}

export interface UseVibeChatOptions {
  onSessionId?: (sessionId: string | null) => void
}

export function useVibeChat(_options: UseVibeChatOptions = {}) {
  const messages = ref<ChatMessage[]>([]) as Ref<ChatMessage[]>
  const currentSessionId = ref<string | null>(null)
  const sending = ref(false)
  const error = ref('')
  const abortController = ref<AbortController | null>(null)

  let msgSeq = 0
  function nextId(): string {
    msgSeq += 1
    return `msg-${Date.now()}-${msgSeq}`
  }

  async function sendMessage(
    text: string,
    targetPath: string,
    agentType: string,
    model?: string,
  ): Promise<void> {
    const trimmed = text.trim()
    if (!trimmed || sending.value) return

    const userMsg: ChatMessage = {
      id: nextId(),
      role: 'user',
      content: trimmed,
      events: [],
      timestamp: Date.now(),
      streaming: false,
    }
    messages.value.push(userMsg)

    const assistantMsg: ChatMessage = {
      id: nextId(),
      role: 'assistant',
      content: '',
      events: [],
      timestamp: Date.now(),
      streaming: true,
    }
    messages.value.push(assistantMsg)

    sending.value = true
    error.value = ''

    const controller = new AbortController()
    abortController.value = controller

    try {
      const token = await getSessionToken()
      const response = await fetch('/api/vibe-coding/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          [SESSION_HEADER]: token,
        },
        body: JSON.stringify({
          message: trimmed,
          session_id: currentSessionId.value,
          target_path: targetPath,
          agent_type: agentType,
          ...(model ? { model } : {}),
        }),
        signal: controller.signal,
      })

      if (!response.ok) {
        let detail = `HTTP ${response.status}`
        try {
          const err = await response.json()
          detail = err.detail || detail
        } catch { /* ignore */ }
        throw new Error(detail)
      }

      if (!response.body) throw new Error('Response has no body')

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
          const jsonStr = line.slice(6).trim()
          if (!jsonStr) continue
          try {
            const data = JSON.parse(jsonStr)
            handleSSEEvent(data, assistantMsg)
          } catch {
            // skip malformed JSON
          }
        }
      }
    } catch (e: any) {
      if (e.name === 'AbortError') return
      error.value = e.message
      if (assistantMsg.content === '') {
        assistantMsg.content = `⚠️ ${e.message}`
      }
    } finally {
      assistantMsg.streaming = false
      sending.value = false
      abortController.value = null
    }
  }

  function handleSSEEvent(data: any, assistantMsg: ChatMessage) {
    switch (data.type) {
      case 'stdout':
        if (assistantMsg.content === '') {
          assistantMsg.content = data.content
        } else {
          assistantMsg.content += '\n' + data.content
        }
        break
      case 'event':
        assistantMsg.events.push(data.content)
        // Extract text content from structured events
        const evt = data.content
        if (evt && typeof evt === 'object') {
          if (evt.type === 'text' && typeof evt.text === 'string') {
            assistantMsg.content += (assistantMsg.content ? '\n' : '') + evt.text
          } else if (evt.type === 'progress' && typeof evt.message === 'string') {
            assistantMsg.content += (assistantMsg.content ? '\n' : '') + '🔄 ' + evt.message
          } else if (evt.type === 'tool_use' && typeof evt.title === 'string') {
            assistantMsg.content += (assistantMsg.content ? '\n' : '') + '🔧 ' + evt.title
          }
        }
        break
      case 'session':
        currentSessionId.value = data.session_id
        break
      case 'done':
        if (data.session_id) {
          currentSessionId.value = data.session_id
        }
        if (data.error) {
          error.value = data.error
        }
        break
      case 'error':
        error.value = data.message
        break
    }
  }

  function stopStreaming() {
    abortController.value?.abort()
    sending.value = false
    const last = messages.value[messages.value.length - 1]
    if (last && last.streaming) {
      last.streaming = false
    }
  }

  function clearConversation() {
    stopStreaming()
    messages.value = []
    currentSessionId.value = null
    error.value = ''
  }

  async function loadConversation(sessionId: string, agentType: string): Promise<void> {
    clearConversation()
    currentSessionId.value = sessionId

    try {
      const token = await getSessionToken()
      const response = await fetch(
        `/api/vibe-coding/conversation/${sessionId}?agent_type=${agentType}`,
        {
          headers: { [SESSION_HEADER]: token },
        },
      )
      if (!response.ok) return

      const data = await response.json()
      const conv = data.conversation
      if (!conv || !Array.isArray(conv.messages)) return

      for (const msg of conv.messages) {
        const role = msg.role === 'user' ? 'user' : 'assistant'
        let text = ''
        const events: Record<string, unknown>[] = []

        if (Array.isArray(msg.parts)) {
          for (const part of msg.parts) {
            if (part.type === 'text' && typeof part.text === 'string') {
              text += (text ? '\n' : '') + part.text
            } else if (part.type === 'tool') {
              events.push(part)
              if (typeof part.title === 'string') {
                text += (text ? '\n' : '') + `🔧 ${part.title}`
              }
            } else if (part.type === 'reasoning') {
              events.push(part)
            }
          }
        }

        messages.value.push({
          id: nextId(),
          role,
          content: text,
          events,
          timestamp: msg.created_at || Date.now(),
          streaming: false,
        })
      }
    } catch {
      // silently ignore — user can start a new conversation
    }
  }

  return {
    messages,
    currentSessionId,
    sending,
    error,
    sendMessage,
    stopStreaming,
    clearConversation,
    loadConversation,
  }
}
