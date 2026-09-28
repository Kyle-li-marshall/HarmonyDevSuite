import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import { useNodeOutputs } from '../src/composables/useNodeOutputs'
import type { TaskArtifact, TaskExecution } from '../src/types'


const artifact: TaskArtifact = {
  node_id: 'analyze',
  label: 'Result',
  path: 'nodes/analyze/outputs/result.json',
  name: 'result.json',
  size: 12,
  modified_at: 1,
  type: 'data',
  platform: 'common',
  is_text: true,
  is_directory: false,
  origin: 'current',
  is_current: true,
}

const task = {
  id: 'task-1',
} as TaskExecution

describe('useNodeOutputs', () => {
  it('loads declared outputs and scopes selection to the active node', async () => {
    const fetchArtifacts = vi.fn().mockResolvedValue({
      data: {
        task_id: 'task-1',
        target_root: '/tasks/task-1',
        started_at: null,
        artifacts: {
          analyze: [artifact],
          migrate: [{ ...artifact, node_id: 'migrate', path: 'migrate.json' }],
        },
      },
    })
    const activeNodeId = ref<string | null>('analyze')
    const outputs = useNodeOutputs(ref(task), activeNodeId, {
      fetchArtifacts,
    })

    await outputs.refreshOutputs()
    expect(outputs.activeArtifacts.value).toEqual([artifact])
    outputs.selectArtifact(artifact)
    expect(outputs.selectedArtifact.value).toEqual(artifact)

    activeNodeId.value = 'migrate'
    expect(outputs.selectedArtifact.value).toBeNull()
  })

  it('shares one in-flight load with concurrent callers', async () => {
    let resolveRequest!: (value: unknown) => void
    const fetchArtifacts = vi.fn().mockReturnValue(
      new Promise(resolve => { resolveRequest = resolve }),
    )
    const outputs = useNodeOutputs(ref(task), ref('analyze'), {
      fetchArtifacts,
    })

    const first = outputs.refreshOutputs()
    const second = outputs.refreshOutputs()
    expect(second).toBe(first)
    expect(fetchArtifacts).toHaveBeenCalledTimes(1)

    resolveRequest({
      data: {
        task_id: 'task-1',
        target_root: '',
        started_at: null,
        artifacts: {},
      },
    })
    const [firstResponse, secondResponse] = await Promise.all([first, second])
    expect(firstResponse).toEqual(secondResponse)
    expect(outputs.loading.value).toBe(false)
  })
})
