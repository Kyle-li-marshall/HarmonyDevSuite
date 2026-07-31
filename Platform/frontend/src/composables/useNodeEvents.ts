import { computed, ref, watch } from 'vue'
import type { Ref } from 'vue'

import type { WsMessage } from '../types'


export interface NodeProcessEvent {
  type: string
  phase?: string
  message?: string
  round?: number
  progress?: number
  related_files?: string[]
  permission?: string
  patterns?: string[]
  request_id?: string
  agent_name?: string
  status?: string
  session_id?: string | null
  parent_session_id?: string | null
  duration_seconds?: number | null
  summary?: string | null
  conversation_path?: string | null
  raw?: unknown
}

function normalizeEvent(value: unknown): NodeProcessEvent {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return { type: 'raw', raw: value }
  }
  const record = value as Record<string, unknown>
  return {
    ...record,
    type: typeof record.type === 'string' ? record.type : 'raw',
    raw: typeof record.type === 'string' ? undefined : value,
  } as NodeProcessEvent
}

function eventKey(event: NodeProcessEvent): string {
  return JSON.stringify(event)
}

export function useNodeEvents(
  messages: Ref<WsMessage[]>,
  activeNodeId: Ref<string | null>,
) {
  const eventsByNode = ref<Record<string, NodeProcessEvent[]>>({})
  let processedMessages = 0

  const activeEvents = computed(() => (
    activeNodeId.value
      ? eventsByNode.value[activeNodeId.value] ?? []
      : []
  ))

  function ingest(nodeId: string, value: unknown): void {
    const event = normalizeEvent(value)
    const events = eventsByNode.value[nodeId] ?? []
    const key = eventKey(event)
    if (!events.some(item => eventKey(item) === key)) {
      eventsByNode.value[nodeId] = [...events, event]
    }
  }

  function replayJsonLines(nodeId: string, contents: string): void {
    for (const line of contents.split(/\r?\n/)) {
      if (!line.trim()) continue
      try {
        ingest(nodeId, JSON.parse(line))
      } catch {
        ingest(nodeId, line)
      }
    }
  }

  watch(
    messages,
    current => {
      for (
        let index = processedMessages;
        index < current.length;
        index++
      ) {
        const message = current[index]
        if (
          message.type === 'node_event'
          && message.node_id
          && message.event !== undefined
        ) {
          ingest(message.node_id, message.event)
        }
      }
      processedMessages = current.length
    },
    { deep: true },
  )

  return {
    eventsByNode,
    activeEvents,
    ingest,
    replayJsonLines,
  }
}
