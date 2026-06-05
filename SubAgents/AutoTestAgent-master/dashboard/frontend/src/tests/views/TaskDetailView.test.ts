import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { nextTick } from 'vue'

const {
  mockGetTask,
  mockGetTaskCases,
  mockGetTaskCaseLog,
  mockGetTaskCaseReportData,
  mockCheckBatchCaseDebugSession,
  mockGetTaskCaseReportUrl,
  wsHandlers,
} = vi.hoisted(() => ({
  mockGetTask: vi.fn(),
  mockGetTaskCases: vi.fn().mockResolvedValue([]),
  mockGetTaskCaseLog: vi.fn().mockResolvedValue(''),
  mockGetTaskCaseReportData: vi.fn().mockResolvedValue(null),
  mockCheckBatchCaseDebugSession: vi.fn().mockResolvedValue({ has_session: false, active: false }),
  mockGetTaskCaseReportUrl: vi.fn((id: string, idx: number) => `/api/tasks/${id}/cases/${idx}/report`),
  wsHandlers: {} as Record<string, (data: any) => void>,
}))

vi.mock('@/api', () => ({
  getTask: (...args: any[]) => mockGetTask(...args),
  getTaskCases: (...args: any[]) => mockGetTaskCases(...args),
  getTaskCaseLog: (...args: any[]) => mockGetTaskCaseLog(...args),
  getTaskCaseReportData: (...args: any[]) => mockGetTaskCaseReportData(...args),
  checkBatchCaseDebugSession: (...args: any[]) => mockCheckBatchCaseDebugSession(...args),
  getTaskCaseReportUrl: (id: string, idx: number) => mockGetTaskCaseReportUrl(id, idx),
  deleteTask: vi.fn().mockResolvedValue(undefined),
  createTask: vi.fn().mockResolvedValue({ task_id: 'new-task' }),
  cancelTask: vi.fn().mockResolvedValue({ message: 'ok', task_id: 't1' }),
  openBatchCaseDir: vi.fn().mockResolvedValue(undefined),
  analyzeCase: vi.fn(),
  analyzeTask: vi.fn(),
  startBatchCaseDebugSession: vi.fn(),
  getBatchCaseDebugHistory: vi.fn(),
  stopBatchCaseDebugSession: vi.fn(),
  getBatchCaseDebugChatUrl: vi.fn(),
}))

vi.mock('@/composables/useWebSocket', () => ({
  useWebSocket: () => ({
    on: (event: string, cb: (data: any) => void) => {
      wsHandlers[event] = cb
    },
    connected: { value: false },
  }),
}))

vi.mock('@/ui', () => ({
  UiButton: {
    name: 'UiButton',
    props: ['type', 'size', 'loading', 'disabled'],
    template: '<button :disabled="disabled" :data-type="type"><slot /></button>',
  },
  UiTag: {
    name: 'UiTag',
    props: ['type', 'size', 'effect'],
    template: '<span class="ui-tag"><slot /></span>',
  },
  UiModal: {
    name: 'UiModal',
    props: ['modelValue', 'title', 'width'],
    emits: ['update:modelValue'],
    template: '<div v-if="modelValue" class="ui-modal"><slot /></div>',
  },
  IconArrowLeft: { template: '<i />' },
  IconLoading: { template: '<i />' },
  IconDocument: { template: '<i />' },
  IconMonitor: { template: '<i />' },
  IconChat: { template: '<i />' },
  IconClose: { template: '<i />' },
  IconRefresh: { template: '<i />' },
  IconCalendar: { template: '<i />' },
  IconCheck: { template: '<i />' },
  IconSparkles: { template: '<i />' },
  IconFolder: { template: '<i />' },
  Toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
  confirm: vi.fn().mockResolvedValue(true),
}))

vi.mock('@/components/CaseExecutionDetail.vue', () => ({
  default: {
    name: 'CaseExecutionDetail',
    props: ['reportData', 'status', 'result', 'caseIndex', 'caseDesc', 'batchCases'],
    template: '<div class="case-execution-detail"><slot name="topbar-right" /></div>',
  },
}))

vi.mock('@/components/CaseAnnotation.vue', () => ({
  default: { name: 'CaseAnnotationPanel', template: '<div />' },
}))

vi.mock('@/components/task/TaskLogDrawer.vue', () => ({
  default: { name: 'TaskLogDrawer', template: '<div />' },
}))

vi.mock('@/components/task/TaskAnalysisDrawer.vue', () => ({
  default: { name: 'TaskAnalysisDrawer', template: '<div />' },
}))

import TaskDetailView from '@/views/TaskDetailView.vue'

function createTestRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/tasks/:id', name: 'task-detail', component: TaskDetailView },
      { path: '/tasks', name: 'tasks', component: { template: '<div>Tasks</div>' } },
      { path: '/tasks/:id/debug', name: 'task-debug', component: { template: '<div>Debug</div>' } },
    ],
  })
}

function makeBatchTask(overrides: Record<string, any> = {}) {
  return {
    task_id: 'task-1',
    task: '批量测试任务',
    task_name: '批量测试',
    status: 'running',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T01:00:00Z',
    cases: [{ source: 'test.jsonl', category: 'smoke' }],
    ...overrides,
  }
}

function makeSingleTask(overrides: Record<string, any> = {}) {
  return {
    task_id: 'task-single',
    task: '单用例任务',
    task_name: '单用例',
    status: 'running',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T01:00:00Z',
    cases: null,
    ...overrides,
  }
}

function makeBatchCases(items: Array<Partial<{ exec_index: number; status: string; uuid: string; case_name: string; test_steps: string }>> = []) {
  return items.map((item, i) => ({
    exec_index: item.exec_index ?? i + 1,
    uuid: item.uuid ?? `uuid-${i + 1}`,
    case_name: item.case_name ?? `用例${i + 1}`,
    category: 'smoke',
    test_steps: item.test_steps ?? '打开应用',
    status: item.status ?? 'pending',
    duration_seconds: 0,
    reason: '',
  }))
}

async function mountView(taskId = 'task-1') {
  const router = createTestRouter()
  router.push(`/tasks/${taskId}`)
  await router.isReady()
  const wrapper = mount(TaskDetailView, {
    props: { id: taskId },
    global: {
      plugins: [router],
    },
  })
  await flushPromises()
  return wrapper
}

function findButtonByText(wrapper: any, text: string) {
  return wrapper.findAll('button').find((b: any) => b.text().includes(text))
}

function findAllButtonsByText(wrapper: any, text: string) {
  return wrapper.findAll('button').filter((b: any) => b.text().includes(text))
}

describe('TaskDetailView - 执行中实时查看已完成用例报告', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.useFakeTimers()
    Object.keys(wsHandlers).forEach(k => delete wsHandlers[k])
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  describe('场景 A：任务运行中，已完成用例可操作', () => {
    it('PASS 用例的"查看报告"按钮未被禁用', async () => {
      mockGetTask.mockResolvedValue(makeBatchTask())
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'PASS' },
        { exec_index: 2, status: 'pending' },
      ]))
      mockGetTaskCaseReportData.mockResolvedValue({ events: [{ event_type: 'action', timestamp: '', content: 'step1' }] })

      const wrapper = await mountView()
      await nextTick()

      const btn = findButtonByText(wrapper, '查看报告')
      expect(btn).toBeDefined()
      expect(btn!.attributes('disabled')).toBeUndefined()
    })

    it('PASS 用例的"用例分析"按钮未被禁用', async () => {
      mockGetTask.mockResolvedValue(makeBatchTask())
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'PASS' },
        { exec_index: 2, status: 'pending' },
      ]))
      mockGetTaskCaseReportData.mockResolvedValue({ events: [{ event_type: 'action', timestamp: '', content: 'step1' }] })

      const wrapper = await mountView()
      await nextTick()

      const btn = findButtonByText(wrapper, '用例分析')
      expect(btn).toBeDefined()
      expect(btn!.attributes('disabled')).toBeUndefined()
    })
  })

  describe('场景 B：任务运行中，待执行用例不可操作', () => {
    it('PENDING 用例的"查看报告"按钮被禁用', async () => {
      mockGetTask.mockResolvedValue(makeBatchTask())
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'pending' },
      ]))

      const wrapper = await mountView()
      await nextTick()

      const btn = findButtonByText(wrapper, '查看报告')
      expect(btn).toBeDefined()
      expect(btn!.attributes('disabled')).toBeDefined()
    })
  })

  describe('场景 C：WebSocket case_completed 事件触发刷新', () => {
    it('收到 case_completed 事件后 fetchBatchCases 被调用', async () => {
      mockGetTask.mockResolvedValue(makeBatchTask())
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'PASS' },
      ]))
      mockGetTaskCaseReportData.mockResolvedValue({ events: [{ event_type: 'action', timestamp: '', content: 'step1' }] })

      await mountView()

      mockGetTaskCases.mockClear()
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'PASS' },
        { exec_index: 2, status: 'PASS' },
      ]))

      expect(wsHandlers['case_completed']).toBeDefined()
      wsHandlers['case_completed']({ task_id: 'task-1', exec_index: 2 })
      await flushPromises()

      expect(mockGetTaskCases).toHaveBeenCalledWith('task-1')
    })
  })

  describe('场景 D：任务分析按钮在有已完成用例时显示', () => {
    it('任务运行中且有 PASS 用例时显示"任务分析"按钮', async () => {
      mockGetTask.mockResolvedValue(makeBatchTask())
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'PASS' },
        { exec_index: 2, status: 'pending' },
      ]))
      mockGetTaskCaseReportData.mockResolvedValue({ events: [{ event_type: 'action', timestamp: '', content: 'step1' }] })

      const wrapper = await mountView()
      await nextTick()

      const btn = findButtonByText(wrapper, '任务分析')
      expect(btn).toBeDefined()
    })
  })

  describe('场景 E：单用例任务（统一为批量模式）执行中可查看报告', () => {
    it('单用例任务 status=running 且有 PASS 用例时"查看报告"按钮未被禁用', async () => {
      mockGetTask.mockResolvedValue(makeSingleTask())
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'PASS' },
      ]))
      mockGetTaskCaseReportData.mockResolvedValue({
        events: [{ event_type: 'action', timestamp: '', content: 'step1' }],
      })

      const wrapper = await mountView('task-single')
      await nextTick()

      const btn = findButtonByText(wrapper, '查看报告')
      expect(btn).toBeDefined()
      expect(btn!.attributes('disabled')).toBeUndefined()
    })
  })

  describe('场景 E2：单任务统一为批量模式 — API 调用验证', () => {
    it('单任务应调用 getTaskCases 获取用例列表', async () => {
      mockGetTask.mockResolvedValue(makeSingleTask())
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'PASS' },
      ]))
      mockGetTaskCaseReportData.mockResolvedValue({ events: [] })

      await mountView('task-single')
      expect(mockGetTaskCases).toHaveBeenCalledWith('task-single')
    })

    it('单任务的用例通过 checkBatchCaseDebugSession 检查调试状态', async () => {
      mockGetTask.mockResolvedValue(makeSingleTask())
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'PASS' },
      ]))
      mockGetTaskCaseReportData.mockResolvedValue({ events: [] })

      await mountView('task-single')
      expect(mockCheckBatchCaseDebugSession).toHaveBeenCalled()
    })
  })

  describe('场景 F：任务完成后行为不变', () => {
    it('任务完成后 PASS 用例的"查看报告"按钮未被禁用', async () => {
      mockGetTask.mockResolvedValue(makeBatchTask({ status: 'completed' }))
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'PASS' },
        { exec_index: 2, status: 'FAIL' },
      ]))
      mockGetTaskCaseReportData.mockResolvedValue({ events: [{ event_type: 'action', timestamp: '', content: 'step1' }] })

      const wrapper = await mountView()
      await nextTick()

      const btn = findButtonByText(wrapper, '查看报告')
      expect(btn).toBeDefined()
      expect(btn!.attributes('disabled')).toBeUndefined()
    })

    it('任务完成后 FAIL 用例的"用例分析"按钮未被禁用', async () => {
      mockGetTask.mockResolvedValue(makeBatchTask({ status: 'completed' }))
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'FAIL' },
      ]))
      mockGetTaskCaseReportData.mockResolvedValue({ events: [{ event_type: 'action', timestamp: '', content: 'step1' }] })

      const wrapper = await mountView()
      await nextTick()

      const btn = findButtonByText(wrapper, '用例分析')
      expect(btn).toBeDefined()
      expect(btn!.attributes('disabled')).toBeUndefined()
    })

    it('任务完成后显示"任务分析"按钮', async () => {
      mockGetTask.mockResolvedValue(makeBatchTask({ status: 'completed' }))
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, status: 'PASS' },
      ]))
      mockGetTaskCaseReportData.mockResolvedValue({ events: [{ event_type: 'action', timestamp: '', content: 'step1' }] })

      const wrapper = await mountView()
      await nextTick()

      const btn = findButtonByText(wrapper, '任务分析')
      expect(btn).toBeDefined()
    })
  })
})
