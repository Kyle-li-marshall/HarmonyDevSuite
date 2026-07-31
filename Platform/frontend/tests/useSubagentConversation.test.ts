import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import {
  subagentSessionsFingerprint,
  useSubagentConversation,
} from '../src/composables/useSubagentConversation'
import type { NodeProcessEvent } from '../src/composables/useNodeEvents'


function runningEvent(durationSeconds: number): NodeProcessEvent {
  return {
    type: 'subagent_running',
    phase: 'subagent',
    agent_name: 'self-tester',
    status: 'running',
    session_id: 'ses_child',
    duration_seconds: durationSeconds,
    conversation_path: 'nodes/migrate/subagents/ses_child.json',
  }
}

describe('useSubagentConversation', () => {
  it('refreshes a cached conversation when a newer session event arrives', async () => {
    const sessions = ref<NodeProcessEvent[]>([runningEvent(60)])
    let revision = 0
    const fetchConversation = vi.fn(async () => {
      revision += 1
      return {
        session_id: 'ses_child',
        agent_name: 'self-tester',
        messages: [
          {
            id: `message-${revision}`,
            role: 'assistant',
            agent: 'self-tester',
            parts: [{ type: 'text', text: `progress-${revision}` }],
          },
        ],
      }
    })
    const conversation = useSubagentConversation(
      ref('migrate'),
      sessions,
      path => `/api/tasks/task-1/artifacts/file?path=${path}`,
      { fetchConversation },
    )

    const firstFingerprint = subagentSessionsFingerprint(sessions.value)
    await conversation.selectConversation(sessions.value[0])
    await conversation.selectConversation(sessions.value[0])

    expect(fetchConversation).toHaveBeenCalledTimes(1)
    expect(
      conversation.selectedConversation.value?.messages[0].parts[0].text,
    ).toBe('progress-1')

    sessions.value = [runningEvent(120)]
    expect(subagentSessionsFingerprint(sessions.value)).not.toBe(
      firstFingerprint,
    )
    await conversation.selectConversation(sessions.value[0], true)

    expect(fetchConversation).toHaveBeenCalledTimes(2)
    expect(fetchConversation.mock.calls[1][0]).toContain('_=')
    expect(
      conversation.selectedConversation.value?.messages[0].parts[0].text,
    ).toBe('progress-2')
  })
})
