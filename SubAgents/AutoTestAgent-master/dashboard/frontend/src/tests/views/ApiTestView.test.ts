import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { nextTick } from 'vue'
import type { ApiRecordSummary, ApiRecordDetail, BatchCaseResult, ReportData, ReportEvent } from '@/types'

const {
  mockGetApiRecords,
  mockGetApiRecordDetail,
  mockGetTaskCases,
  mockGetTaskCaseReportData,
} = vi.hoisted(() => ({
  mockGetApiRecords: vi.fn(),
  mockGetApiRecordDetail: vi.fn(),
  mockGetTaskCases: vi.fn().mockResolvedValue([]),
  mockGetTaskCaseReportData: vi.fn().mockResolvedValue(null),
}))

vi.mock('@/api', () => ({
  getApiRecords: (...args: any[]) => mockGetApiRecords(...args),
  getApiRecordDetail: (...args: any[]) => mockGetApiRecordDetail(...args),
  getTaskCases: (...args: any[]) => mockGetTaskCases(...args),
  getTaskCaseReportData: (...args: any[]) => mockGetTaskCaseReportData(...args),
  getTask: vi.fn().mockResolvedValue({}),
  deleteTask: vi.fn().mockResolvedValue(undefined),
  createTask: vi.fn().mockResolvedValue({ task_id: 'new-task' }),
  cancelTask: vi.fn().mockResolvedValue({}),
  openTaskDir: vi.fn().mockResolvedValue(undefined),
  openBatchCaseDir: vi.fn().mockResolvedValue(undefined),
}))

vi.mock('@/ui', () => ({
  IconLoading: { template: '<i class="icon-loading" />' },
  Toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

import ApiTestView from '@/views/ApiTestView.vue'

function makeRecord(id: number, stepNumber: number | null, overrides: Record<string, any> = {}): ApiRecordSummary {
  return {
    id,
    run_id: null,
    step_number: stepNumber,
    timestamp: '2026-01-01T00:00:00Z',
    model: 'gpt-4',
    source: 'test',
    is_stream: false,
    duration_ms: 100,
    prompt_tokens: 10,
    completion_tokens: 20,
    total_tokens: 30,
    error: null,
    response_truncated: false,
    request_preview: '',
    response_preview: '',
    ...overrides,
  }
}

function makeRecordDetail(id: number, stepNumber: number | null, overrides: Record<string, any> = {}): ApiRecordDetail {
  return {
    id,
    run_id: null,
    step_number: stepNumber,
    timestamp: '2026-01-01T00:00:00Z',
    model: 'gpt-4',
    source: 'test',
    is_stream: false,
    duration_ms: 200,
    prompt_tokens: 50,
    completion_tokens: 100,
    total_tokens: 150,
    error: null,
    response_truncated: false,
    request_params: { messages: [{ role: 'user', content: 'hello' }] },
    response_data: { choices: [{ message: { content: 'world' }, finish_reason: 'stop' }] },
    ...overrides,
  }
}

function makeCaseResult(execIndex: number, overrides: Record<string, any> = {}): BatchCaseResult {
  return {
    exec_index: execIndex,
    uuid: `uuid-${execIndex}`,
    case_name: `用例${execIndex}`,
    category: 'smoke',
    test_steps: '打开应用',
    status: 'PASS',
    duration_seconds: 10,
    reason: '',
    ...overrides,
  }
}

function createTestRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/api-test', name: 'api-test', component: ApiTestView },
      { path: '/tasks/:id', name: 'task-detail', component: { template: '<div>TaskDetail</div>' } },
      { path: '/', name: 'home', component: { template: '<div>Home</div>' } },
    ],
  })
}

async function mountView(query: Record<string, string> = { taskId: 'task-1', execIndex: '1' }) {
  const router = createTestRouter()
  const queryString = Object.entries(query).map(([k, v]) => `${k}=${v}`).join('&')
  router.push(`/api-test?${queryString}`)
  await router.isReady()

  const wrapper = mount(ApiTestView, {
    global: {
      plugins: [router],
      stubs: {
        IconLoading: { template: '<i />' },
      },
    },
  })
  await flushPromises()
  return { wrapper, router }
}

function makeReportEvent(stepNumber: number | null, overrides: Record<string, any> = {}): ReportEvent {
  return {
    event_type: 'planner_tool_call',
    timestamp: '2026-01-01T00:00:00Z',
    content: 'Called: click',
    step_number: stepNumber,
    data: { action: 'click', arguments: { log: '点击按钮' } },
    ...overrides,
  }
}

function makeReportData(events: ReportEvent[] = []): ReportData {
  return {
    test_case: '测试用例',
    task: '测试任务',
    start_time: '2026-01-01T00:00:00Z',
    end_time: '2026-01-01T00:01:00Z',
    total_tokens: { input: 100, output: 200 },
    events,
  }
}

describe('ApiTestView - goBack 导航参数传递', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetTaskCases.mockResolvedValue([])
    mockGetTaskCaseReportData.mockResolvedValue(null)
  })

  it('有 taskId 且选中记录有 step_number 时，导航到 task-detail 并传递 stepNumber', async () => {
    const records = [makeRecord(1, 3)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 3))

    const { wrapper, router } = await mountView()
    await nextTick()

    const pushSpy = vi.spyOn(router, 'push')
    await wrapper.find('.back-btn').trigger('click')
    await flushPromises()

    expect(pushSpy).toHaveBeenCalledWith({
      name: 'task-detail',
      params: { id: 'task-1' },
      query: { stepNumber: 3 },
    })
  })

  it('有 taskId 但选中记录无 step_number 时，导航到 task-detail 不传 stepNumber', async () => {
    const records = [makeRecord(1, null)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, null))

    const { wrapper, router } = await mountView()
    await nextTick()

    const pushSpy = vi.spyOn(router, 'push')
    await wrapper.find('.back-btn').trigger('click')
    await flushPromises()

    expect(pushSpy).toHaveBeenCalledWith({
      name: 'task-detail',
      params: { id: 'task-1' },
      query: undefined,
    })
  })

  it('无 taskId 时调用 router.back()', async () => {
    const records = [makeRecord(1, 1)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 1))

    const { wrapper, router } = await mountView({ execIndex: '1' })
    await nextTick()

    const backSpy = vi.spyOn(router, 'back')
    await wrapper.find('.back-btn').trigger('click')
    await flushPromises()

    expect(backSpy).toHaveBeenCalled()
  })
})

describe('ApiTestView - navigateToStep 函数', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetTaskCases.mockResolvedValue([])
    mockGetTaskCaseReportData.mockResolvedValue(null)
  })

  it('点击步骤导航按钮时，导航到 task-detail 并传递 execIndex 和 stepNumber', async () => {
    const records = [makeRecord(1, 5)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 5))

    const { wrapper, router } = await mountView({ taskId: 'task-1', execIndex: '3' })
    await nextTick()

    const pushSpy = vi.spyOn(router, 'push')
    const navBtn = wrapper.find('.step-nav-btn')
    expect(navBtn.exists()).toBe(true)
    await navBtn.trigger('click')
    await flushPromises()

    expect(pushSpy).toHaveBeenCalledWith({
      name: 'task-detail',
      params: { id: 'task-1' },
      query: { execIndex: 3, stepNumber: 5 },
    })
  })

  it('记录 step_number 为 null 时显示 "未关联步骤" 而非导航按钮', async () => {
    const records = [makeRecord(1, null)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, null))

    const { wrapper } = await mountView()
    await nextTick()

    expect(wrapper.find('.step-nav-btn').exists()).toBe(false)
    expect(wrapper.find('.detail-step-na').exists()).toBe(true)
    expect(wrapper.find('.detail-step-na').text()).toContain('未关联步骤')
  })
})

describe('ApiTestView - 用例信息条', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetTaskCases.mockResolvedValue([])
    mockGetTaskCaseReportData.mockResolvedValue(null)
  })

  it('成功获取用例信息时显示状态徽标和名称', async () => {
    const records = [makeRecord(1, 1)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 1))
    mockGetTaskCases.mockResolvedValue([
      makeCaseResult(1, { status: 'PASS', case_name: '登录测试' }),
    ])

    const { wrapper } = await mountView()
    await nextTick()

    const caseInfoBar = wrapper.find('.case-info-bar')
    expect(caseInfoBar.exists()).toBe(true)
    expect(wrapper.find('.case-status-badge').text()).toBe('PASS')
    expect(wrapper.find('.case-status-badge').classes()).toContain('case-status-PASS')
    expect(wrapper.find('.case-info-name').text()).toBe('登录测试')
  })

  it('FAIL 用例显示 FAIL 状态徽标', async () => {
    const records = [makeRecord(1, 1)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 1))
    mockGetTaskCases.mockResolvedValue([
      makeCaseResult(1, { status: 'FAIL', case_name: '失败测试' }),
    ])

    const { wrapper } = await mountView()
    await nextTick()

    expect(wrapper.find('.case-status-badge').text()).toBe('FAIL')
    expect(wrapper.find('.case-status-badge').classes()).toContain('case-status-FAIL')
  })

  it('用例信息获取失败时不显示信息条', async () => {
    const records = [makeRecord(1, 1)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 1))
    mockGetTaskCases.mockRejectedValue(new Error('Network error'))

    const { wrapper } = await mountView()
    await nextTick()

    expect(wrapper.find('.case-info-bar').exists()).toBe(false)
  })

  it('execIndex 不匹配任何用例时不显示信息条', async () => {
    const records = [makeRecord(1, 1)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 1))
    mockGetTaskCases.mockResolvedValue([
      makeCaseResult(2, { status: 'PASS', case_name: '其他用例' }),
    ])

    const { wrapper } = await mountView()
    await nextTick()

    expect(wrapper.find('.case-info-bar').exists()).toBe(false)
  })
})

describe('ApiTestView - API 记录获取', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetTaskCases.mockResolvedValue([])
    mockGetTaskCaseReportData.mockResolvedValue(null)
  })

  it('调用 getApiRecords 时始终获取全部记录（不传 step_number）', async () => {
    const records = [makeRecord(1, 1)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 1))

    await mountView({ taskId: 'task-1', execIndex: '1', stepNumber: '2' })
    await nextTick()

    expect(mockGetApiRecords).toHaveBeenCalledWith('task-1', 1, { page_size: 100 })
  })

  it('getApiRecords 失败时显示空状态', async () => {
    mockGetApiRecords.mockRejectedValue(new Error('Server error'))

    const { wrapper } = await mountView()
    await nextTick()

    expect(wrapper.find('.empty-state').exists()).toBe(true)
  })

  it('无 taskId 或 execIndex 时不发起请求', async () => {
    mockGetApiRecords.mockResolvedValue({ records: [], total: 0, page: 1, page_size: 100 })

    const router = createTestRouter()
    router.push('/api-test')
    await router.isReady()

    const wrapper = mount(ApiTestView, {
      global: {
        plugins: [router],
        stubs: { IconLoading: { template: '<i />' } },
      },
    })
    await flushPromises()

    expect(mockGetApiRecords).not.toHaveBeenCalled()
    expect(mockGetTaskCases).not.toHaveBeenCalled()
  })
})

describe('ApiTestView - 边界情况: step_number=0 与 execIndex=0', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetTaskCases.mockResolvedValue([])
    mockGetTaskCaseReportData.mockResolvedValue(null)
  })

  it('step_number=0 时显示步骤导航按钮（而非"未关联步骤"）', async () => {
    const records = [makeRecord(1, 0)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 0))

    const { wrapper } = await mountView()
    await nextTick()

    expect(wrapper.find('.step-nav-btn').exists()).toBe(true)
    expect(wrapper.find('.detail-step-na').exists()).toBe(false)
    expect(wrapper.find('.step-nav-btn').text()).toContain('Step 0')
  })

  it('step_number=0 时 goBack 正确传递 stepNumber: 0', async () => {
    const records = [makeRecord(1, 0)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 0))

    const { wrapper, router } = await mountView()
    await nextTick()

    const pushSpy = vi.spyOn(router, 'push')
    await wrapper.find('.back-btn').trigger('click')
    await flushPromises()

    expect(pushSpy).toHaveBeenCalledWith({
      name: 'task-detail',
      params: { id: 'task-1' },
      query: { stepNumber: 0 },
    })
  })

  it('execIndex=0 时应正常发起 API 请求', async () => {
    const records = [makeRecord(1, 1)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 1))
    mockGetTaskCases.mockResolvedValue([
      makeCaseResult(0, { status: 'PASS', case_name: '用例0' }),
    ])

    const { wrapper } = await mountView({ taskId: 'task-1', execIndex: '0' })
    await nextTick()

    expect(mockGetApiRecords).toHaveBeenCalledWith('task-1', 0, { page_size: 100 })
    expect(mockGetTaskCases).toHaveBeenCalledWith('task-1')
    expect(wrapper.findAll('.record-item').length).toBe(1)
  })

  it('execIndex=0 时用例信息条应正确匹配', async () => {
    const records = [makeRecord(1, 1)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 1))
    mockGetTaskCases.mockResolvedValue([
      makeCaseResult(0, { status: 'FAIL', case_name: '用例0' }),
    ])

    const { wrapper } = await mountView({ taskId: 'task-1', execIndex: '0' })
    await nextTick()

    const caseInfoBar = wrapper.find('.case-info-bar')
    expect(caseInfoBar.exists()).toBe(true)
    expect(wrapper.find('.case-status-badge').text()).toBe('FAIL')
    expect(wrapper.find('.case-info-name').text()).toBe('用例0')
  })

  it('navigateToStep 对 step_number=0 的记录正确导航', async () => {
    const records = [makeRecord(1, 0)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 0))

    const { wrapper, router } = await mountView({ taskId: 'task-1', execIndex: '1' })
    await nextTick()

    const pushSpy = vi.spyOn(router, 'push')
    const navBtn = wrapper.find('.step-nav-btn')
    expect(navBtn.exists()).toBe(true)
    await navBtn.trigger('click')
    await flushPromises()

    expect(pushSpy).toHaveBeenCalledWith({
      name: 'task-detail',
      params: { id: 'task-1' },
      query: { execIndex: 1, stepNumber: 0 },
    })
  })
})

describe('ApiTestView - stepNameMap in detail step link', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetTaskCases.mockResolvedValue([])
    mockGetTaskCaseReportData.mockResolvedValue(null)
  })

  it('stepNameMap populated from buildStepNameMap using caseInfo.test_steps and reportData.events', async () => {
    const events = [
      makeReportEvent(1, { data: { action: 'click', arguments: { log: '点击搜索按钮' } } }),
      makeReportEvent(3, { data: { action: 'input_text', arguments: { log: '输入关键词' } } }),
    ]
    mockGetTaskCaseReportData.mockResolvedValue(makeReportData(events))
    mockGetTaskCases.mockResolvedValue([
      makeCaseResult(1, { test_steps: '1.打开设置\n2.等待加载' }),
    ])

    const records = [makeRecord(1, 1), makeRecord(2, 3)]
    mockGetApiRecords.mockResolvedValue({ records, total: 2, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockImplementation((_taskId: string, _execIndex: number, id: number) => {
      if (id === 1) return Promise.resolve(makeRecordDetail(1, 1))
      if (id === 2) return Promise.resolve(makeRecordDetail(2, 3))
      return Promise.resolve(makeRecordDetail(1, 1))
    })

    const { wrapper } = await mountView()
    await nextTick()

    const navBtn = wrapper.find('.step-nav-btn')
    expect(navBtn.exists()).toBe(true)
    expect(navBtn.text()).toContain('打开设置')
    expect(navBtn.text()).not.toContain('Step 1')

    await wrapper.findAll('.record-item')[1].trigger('click')
    await flushPromises()
    await nextTick()

    const navBtn2 = wrapper.find('.step-nav-btn')
    expect(navBtn2.text()).toContain('输入关键词')
  })

  it('detail step link shows step name from stepNameMap when record has step_number', async () => {
    const events = [
      makeReportEvent(1, { data: { action: 'click', arguments: { log: '点击登录按钮' } } }),
    ]
    mockGetTaskCaseReportData.mockResolvedValue(makeReportData(events))

    const records = [makeRecord(1, 1)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 1))

    const { wrapper } = await mountView()
    await nextTick()

    const navBtn = wrapper.find('.step-nav-btn')
    expect(navBtn.exists()).toBe(true)
    expect(navBtn.text()).toContain('点击登录按钮')
    expect(navBtn.text()).not.toContain('Step 1')
  })

  it('fallback to Step N when stepNameMap has no entry for a step', async () => {
    mockGetTaskCaseReportData.mockResolvedValue(null)

    const records = [makeRecord(1, 5)]
    mockGetApiRecords.mockResolvedValue({ records, total: 1, page: 1, page_size: 100 })
    mockGetApiRecordDetail.mockResolvedValue(makeRecordDetail(1, 5))

    const { wrapper } = await mountView()
    await nextTick()

    const navBtn = wrapper.find('.step-nav-btn')
    expect(navBtn.exists()).toBe(true)
    expect(navBtn.text()).toContain('Step 5')
  })
})