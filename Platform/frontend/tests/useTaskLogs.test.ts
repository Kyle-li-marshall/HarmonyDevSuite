import { describe, expect, it } from 'vitest'
import { nextTick, ref } from 'vue'

import { useTaskLogs } from '../src/composables/useTaskLogs'
import type { TaskExecution } from '../src/types'


const task = {
  pipeline: {
    nodes: [
      {
        id: 'analyze',
        status: 'in_progress',
        stdout_lines: ['restored'],
        sub_nodes: [],
      },
    ],
  },
} as TaskExecution

describe('useTaskLogs', () => {
  it('hydrates persisted lines and identifies a live active node', () => {
    const stdoutLines = ref<Record<string, string[]>>({})
    const logs = useTaskLogs({
      task: ref(task),
      liveStatus: ref('running'),
      activeNodeId: ref('analyze'),
      nodeStatuses: ref({ analyze: 'in_progress' }),
      stdoutLines,
      activeTab: ref('log'),
    })

    logs.hydrateHistoricalLogs(task)

    expect(logs.getStdoutForNode('analyze')).toEqual(['restored'])
    expect(logs.activeLogIsLive.value).toBe(true)
  })

  it('counts lines received while another tab is active and clears on return', async () => {
    const activeTab = ref('artifact')
    const stdoutLines = ref<Record<string, string[]>>({})
    const logs = useTaskLogs({
      task: ref(task),
      liveStatus: ref('running'),
      activeNodeId: ref('analyze'),
      nodeStatuses: ref({}),
      stdoutLines,
      activeTab,
    })

    stdoutLines.value.analyze = ['new line']
    await nextTick()
    expect(logs.unreadLogCount.value).toBe(1)

    activeTab.value = 'log'
    await nextTick()
    expect(logs.unreadLogCount.value).toBe(0)
  })
})
