import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import { useTaskLifecycle } from '../src/composables/useTaskLifecycle'
import type { TaskExecution } from '../src/types'


function task(status: TaskExecution['status']): TaskExecution {
  return {
    id: 'task-1',
    scenario_id: 'static',
    scenario_name: 'Static',
    status,
    pipeline: {
      nodes: [],
      inputs: {},
      custom: false,
      available_skills: [],
      available_subagents: [],
    },
    android_project_path: '/source',
    target_project_path: '/target',
    assets_output_path: null,
    report_output_path: null,
    single_test_case: null,
    batch_test_cases: null,
    device_sn: null,
    coding_agent_type: 'opencode',
    workflow_inputs: {},
    selected_node_ids: null,
    report_language: 'zh',
    created_at: '',
    started_at: null,
    ended_at: null,
  }
}

describe('useTaskLifecycle', () => {
  it('loads and refreshes task facts through the injected API', async () => {
    const fetchTask = vi
      .fn()
      .mockResolvedValueOnce({ data: task('created') })
      .mockResolvedValueOnce({ data: task('completed') })
    const lifecycle = useTaskLifecycle(ref('task-1'), {
      fetchTask,
    })

    await lifecycle.loadTask()
    expect(lifecycle.liveStatus.value).toBe('created')
    await lifecycle.refreshTask()
    expect(lifecycle.liveStatus.value).toBe('completed')
    expect(lifecycle.isCompleted.value).toBe(true)
    expect(fetchTask).toHaveBeenCalledTimes(2)
  })

  it('prefers connected stream state and falls back to persisted state', async () => {
    const connected = ref(false)
    const streamStatus = ref<string | null>('running')
    const lifecycle = useTaskLifecycle(ref('task-1'), {
      connected,
      streamStatus,
      fetchTask: vi.fn().mockResolvedValue({ data: task('created') }),
    })
    await lifecycle.loadTask()

    expect(lifecycle.liveStatus.value).toBe('created')
    connected.value = true
    expect(lifecycle.liveStatus.value).toBe('running')
  })

  it('stops polling cleanly', async () => {
    vi.useFakeTimers()
    const fetchTask = vi.fn().mockResolvedValue({ data: task('running') })
    const lifecycle = useTaskLifecycle(ref('task-1'), {
      fetchTask,
      pollIntervalMs: 50,
    })
    lifecycle.startPolling()
    await vi.advanceTimersByTimeAsync(120)
    expect(fetchTask).toHaveBeenCalledTimes(2)

    lifecycle.stopPolling()
    await vi.advanceTimersByTimeAsync(120)
    expect(fetchTask).toHaveBeenCalledTimes(2)
    vi.useRealTimers()
  })
})
