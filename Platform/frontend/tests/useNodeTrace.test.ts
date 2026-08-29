import { afterEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

const { getNodeTraceMock } = vi.hoisted(() => ({
  getNodeTraceMock: vi.fn(),
}))

vi.mock('../src/api', () => ({
  getNodeTrace: getNodeTraceMock,
}))

import { useNodeTrace } from '../src/composables/useNodeTrace'


const emptyTrace = { messages: [], timings: {} }

describe('useNodeTrace', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    getNodeTraceMock.mockReset()
  })

  it('pending node gets a one-shot load but no continuous polling', async () => {
    vi.useFakeTimers()
    getNodeTraceMock.mockResolvedValue({ data: emptyTrace })
    const taskId = ref<string | null>('task-1')
    const nodeId = ref<string | null>('analyze')
    const nodeStatus = ref<string | null>('pending')
    const { trace } = useNodeTrace(taskId, nodeId, nodeStatus)
    await nextTick()
    // initial load from the [taskId, nodeId] watcher
    expect(getNodeTraceMock).toHaveBeenCalledTimes(1)

    // No polling should happen while the node is only pending
    await vi.advanceTimersByTimeAsync(10000)
    expect(getNodeTraceMock).toHaveBeenCalledTimes(1)

    // When it transitions pending->running, isLive stays true (no fresh
    // load) but the shouldPoll watcher starts continuous polling.
    nodeStatus.value = 'running'
    await nextTick()
    const baseline = getNodeTraceMock.mock.calls.length
    expect(baseline).toBe(1)
    await vi.advanceTimersByTimeAsync(6000)
    expect(getNodeTraceMock.mock.calls.length).toBeGreaterThan(baseline)
    vi.useRealTimers()
    expect(trace.value).toBeDefined()
  })

  it('running node polls periodically', async () => {
    vi.useFakeTimers()
    getNodeTraceMock.mockResolvedValue({ data: emptyTrace })
    const taskId = ref<string | null>('task-2')
    const nodeId = ref<string | null>('migrate')
    const nodeStatus = ref<string | null>('running')
    useNodeTrace(taskId, nodeId, nodeStatus)
    await nextTick()
    const initial = getNodeTraceMock.mock.calls.length

    await vi.advanceTimersByTimeAsync(9000) // ~3 polls at 3s interval
    expect(getNodeTraceMock.mock.calls.length).toBeGreaterThanOrEqual(initial + 2)
    vi.useRealTimers()
  })

  it('terminal status stops polling and performs a final load', async () => {
    vi.useFakeTimers()
    getNodeTraceMock.mockResolvedValue({ data: emptyTrace })
    const taskId = ref<string | null>('task-3')
    const nodeId = ref<string | null>('validate')
    const nodeStatus = ref<string | null>('running')
    useNodeTrace(taskId, nodeId, nodeStatus)
    await nextTick()

    nodeStatus.value = 'succeeded'
    await nextTick()
    const afterFinal = getNodeTraceMock.mock.calls.length

    await vi.advanceTimersByTimeAsync(10000)
    // no additional polling after the node reaches a terminal state
    expect(getNodeTraceMock.mock.calls.length).toBe(afterFinal)
    vi.useRealTimers()
  })

  it('cancelled->pending transition reloads without continuous polling', async () => {
    vi.useFakeTimers()
    getNodeTraceMock.mockResolvedValue({ data: emptyTrace })
    const taskId = ref<string | null>('task-4')
    const nodeId = ref<string | null>('analyze')
    const nodeStatus = ref<string | null>('cancelled')
    useNodeTrace(taskId, nodeId, nodeStatus)
    await nextTick()
    const baseline = getNodeTraceMock.mock.calls.length

    // Simulate resume-from-failed: backend resets node to pending.
    nodeStatus.value = 'pending'
    await nextTick()
    // isLive flips false->true, clearing stale trace and reloading once
    expect(getNodeTraceMock.mock.calls.length).toBe(baseline + 1)

    await vi.advanceTimersByTimeAsync(10000)
    expect(getNodeTraceMock.mock.calls.length).toBe(baseline + 1)
    vi.useRealTimers()
  })
})
