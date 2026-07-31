import { computed, ref } from 'vue'
import type { Ref } from 'vue'

import type { NodeProcessEvent } from './useNodeEvents'


export interface SubagentConversationPart {
  type: string
  text?: string
  tool?: string
  status?: string
  title?: string
  input?: unknown
  output?: unknown
  error?: unknown
}

export interface SubagentConversationMessage {
  id: string
  role: string
  agent: string
  parts: SubagentConversationPart[]
}

export interface SubagentConversation {
  session_id: string
  title?: string
  agent_name?: string
  messages: SubagentConversationMessage[]
}

interface SubagentConversationOptions {
  fetchConversation?: (url: string) => Promise<SubagentConversation>
  loadErrorMessage?: string
}

async function fetchConversationFromArtifact(
  url: string,
): Promise<SubagentConversation> {
  const response = await fetch(url, { cache: 'no-store' })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return await response.json() as SubagentConversation
}

function cacheBustedUrl(url: string): string {
  const separator = url.includes('?') ? '&' : '?'
  return `${url}${separator}_=${Date.now()}`
}

export function subagentSessionsFingerprint(
  sessions: NodeProcessEvent[],
): string {
  return sessions
    .map(event => [
      event.session_id,
      event.conversation_path,
      event.status,
      event.duration_seconds,
      event.summary,
    ].join(':'))
    .join('|')
}

export function useSubagentConversation(
  activeNodeId: Ref<string | null>,
  activeSessions: Ref<NodeProcessEvent[]>,
  artifactUrl: (path: string) => string,
  options: SubagentConversationOptions = {},
) {
  const selectedSessionId = ref('')
  const loading = ref(false)
  const error = ref('')
  const conversationCache = ref<Record<string, SubagentConversation>>({})
  const requestVersions: Record<string, number> = {}
  const fetchConversation = (
    options.fetchConversation ?? fetchConversationFromArtifact
  )

  const selectedEvent = computed(() => (
    activeSessions.value.find(
      event => event.session_id === selectedSessionId.value,
    ) ?? null
  ))

  const selectedConversation = computed(() => (
    selectedSessionId.value
      ? conversationCache.value[selectedSessionId.value] ?? null
      : null
  ))

  async function selectConversation(
    event: NodeProcessEvent,
    force = false,
  ): Promise<void> {
    const sessionId = event.session_id || ''
    const conversationPath = event.conversation_path || (
      sessionId && activeNodeId.value
        ? `nodes/${activeNodeId.value}/subagents/${sessionId}.json`
        : ''
    )
    selectedSessionId.value = sessionId
    error.value = ''
    if (!sessionId || !conversationPath) return
    if (!force && conversationCache.value[sessionId]) return

    const requestVersion = (requestVersions[sessionId] ?? 0) + 1
    requestVersions[sessionId] = requestVersion
    if (!conversationCache.value[sessionId]) loading.value = true
    try {
      const conversation = await fetchConversation(
        cacheBustedUrl(artifactUrl(conversationPath)),
      )
      if (requestVersions[sessionId] !== requestVersion) return
      conversationCache.value = {
        ...conversationCache.value,
        [sessionId]: conversation,
      }
    } catch (reason: any) {
      if (requestVersions[sessionId] !== requestVersion) return
      error.value = (
        reason?.message
        || options.loadErrorMessage
        || 'Failed to load subagent conversation'
      )
    } finally {
      if (requestVersions[sessionId] === requestVersion) {
        loading.value = false
      }
    }
  }

  return {
    selectedSessionId,
    selectedEvent,
    selectedConversation,
    loading,
    error,
    conversationCache,
    selectConversation,
  }
}
