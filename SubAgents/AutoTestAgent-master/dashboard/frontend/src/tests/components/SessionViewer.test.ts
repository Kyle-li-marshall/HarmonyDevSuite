import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount } from '@vue/test-utils'

const {
  mockGetTaskSessionHistory,
  mockReadSessionFile,
} = vi.hoisted(() => ({
  mockGetTaskSessionHistory: vi.fn().mockResolvedValue({ history: [] }),
  mockReadSessionFile: vi.fn().mockResolvedValue({ history: [] }),
}))

vi.mock('@/api', () => ({
  getTaskSessionHistory: (...args: any[]) => mockGetTaskSessionHistory(...args),
  readSessionFile: (...args: any[]) => mockReadSessionFile(...args),
}))

vi.mock('@/ui', () => ({
  IconLoading: { template: '<i />' },
  IconWarning: { template: '<i />' },
}))

vi.mock('marked', () => ({
  marked: { parse: (text: string) => text },
}))

import SessionViewer from '@/components/SessionViewer.vue'

describe('SessionViewer - execIndex prop', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('execIndex is defined as an optional prop', () => {
    const props = (SessionViewer as any).props
    expect(props.execIndex).toBeDefined()
    expect(props.execIndex.required).toBe(false)
  })

  it('accepts execIndex as number', () => {
    const wrapper = mount(SessionViewer, {
      props: {
        taskId: 'task-1',
        execIndex: 1,
      },
    })
    expect(wrapper.exists()).toBe(true)
  })

  // TASK-3: 更新断言以匹配新的分页参数签名 (taskId, execIndex, limit, offset)
  it('calls getTaskSessionHistory with correct taskId, execIndex and pagination params', async () => {
    mockGetTaskSessionHistory.mockResolvedValueOnce({ history: [] })
    mount(SessionViewer, {
      props: {
        taskId: 'task-1',
        execIndex: 1,
      },
    })
    expect(mockGetTaskSessionHistory).toHaveBeenCalledWith('task-1', 1, 50, 0)
  })

  it('calls getTaskSessionHistory with execIndex for single task (exec_index=1)', async () => {
    mockGetTaskSessionHistory.mockResolvedValueOnce({ history: [] })
    mount(SessionViewer, {
      props: {
        taskId: 'single-task-id',
        execIndex: 1,
      },
    })
    expect(mockGetTaskSessionHistory).toHaveBeenCalledWith('single-task-id', 1, 50, 0)
  })

  // TASK-3: 更新断言以匹配新的分页参数签名 (dbPath, limit, offset)
  it('uses dbPath instead of taskId when dbPath is provided', async () => {
    mockReadSessionFile.mockResolvedValueOnce({ history: [] })
    mount(SessionViewer, {
      props: {
        execIndex: 1,
        dbPath: '/path/to/debug_session.db',
      },
    })
    expect(mockReadSessionFile).toHaveBeenCalledWith('/path/to/debug_session.db', 50, 0)
    expect(mockGetTaskSessionHistory).not.toHaveBeenCalled()
  })
})
