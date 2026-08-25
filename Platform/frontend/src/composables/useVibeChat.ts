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
  const messages = ref<ChatMessage[]>([])
  const currentSessionId = ref<string | null>(null)
  const sending = ref(false)
  const error = ref('')
  const abortController = ref<AbortController | null>(null)

  let msgSeq = 0
  function nextId(): string {
    msgSeq += 1
    return `msg-${Date.now()}-${msgSeq}`
  }

  /** Append content to a message and trigger reactivity by splice. */
  function appendContent(msgId: string, text: string, prefix = '') {
    const msg = messages.value.find(m => m.id === msgId)
    if (!msg) return
    if (msg.content === '') {
      msg.content = prefix + text
    } else {
      msg.content += '\n' + (prefix ? prefix + text : text)
    }
    // Force reactivity by replacing the array element reference
    const idx = messages.value.indexOf(msg)
    if (idx >= 0) {
      messages.value.splice(idx, 1, { ...msg })
    }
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

    const assistantId = nextId()
    messages.value.push({
      id: assistantId,
      role: 'assistant',
      content: '',
      events: [],
      timestamp: Date.now(),
      streaming: true,
    })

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
            handleSSEEvent(data, assistantId)
          } catch {
            // skip malformed JSON
          }
        }
      }
    } catch (e: any) {
      if (e.name === 'AbortError') return
      error.value = e.message
      appendContent(assistantId, e.message, '⚠️ ')
    } finally {
      const msg = messages.value.find(m => m.id === assistantId)
      if (msg) {
        msg.streaming = false
        const idx = messages.value.indexOf(msg)
        if (idx >= 0) messages.value.splice(idx, 1, { ...msg })
      }
      sending.value = false
      abortController.value = null
    }
  }

  function handleSSEEvent(data: any, assistantId: string) {
    switch (data.type) {
      case 'stdout':
        appendContent(assistantId, data.content)
        break
      case 'event':
        {
          const evt = data.content
          if (evt && typeof evt === 'object') {
            if (evt.type === 'text' && typeof evt.text === 'string') {
              appendContent(assistantId, evt.text)
            } else if (evt.type === 'progress' && typeof evt.message === 'string') {
              appendContent(assistantId, evt.message, '🔄 ')
            } else if (evt.type === 'tool_use' && typeof evt.title === 'string') {
              appendContent(assistantId, evt.title, '🔧 ')
            }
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
      messages.value.splice(messages.value.length - 1, 1, { ...last })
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

      const loaded: ChatMessage[] = []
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

        loaded.push({
          id: nextId(),
          role,
          content: text,
          events,
          timestamp: msg.created_at || Date.now(),
          streaming: false,
        })
      }
      messages.value = loaded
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
