import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import CasesView from '@/views/CasesView.vue'
import type { CaseItem } from '@/types'

const {
  mockListCases,
  mockListCasesPaginated,
  mockListDomains,
  mockListApps,
  mockCreateTask,
  mockBatchDeleteCases,
  mockGetCasesExecutionHistory,
  mockConfirm,
  mockToast,
} = vi.hoisted(() => ({
  mockListCases: vi.fn().mockResolvedValue([]),
  mockListCasesPaginated: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  mockListDomains: vi.fn().mockResolvedValue([]),
  mockListApps: vi.fn().mockResolvedValue([]),
  mockCreateTask: vi.fn(),
  mockBatchDeleteCases: vi.fn(),
  mockGetCasesExecutionHistory: vi.fn().mockResolvedValue({}),
  mockConfirm: vi.fn().mockResolvedValue(true),
  mockToast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

vi.mock('@/api', () => ({
  listCases: (...args: any[]) => mockListCases(...args),
  listCasesPaginated: (...args: any[]) => mockListCasesPaginated(...args),
  listDomains: (...args: any[]) => mockListDomains(...args),
  listApps: (...args: any[]) => mockListApps(...args),
  createTask: (...args: any[]) => mockCreateTask(...args),
  batchDeleteCases: (...args: any[]) => mockBatchDeleteCases(...args),
  getCasesExecutionHistory: (...args: any[]) => mockGetCasesExecutionHistory(...args),
}))

vi.mock('@/ui', () => ({
  UiButton: {
    name: 'UiButton',
    props: ['type', 'size', 'loading', 'disabled'],
    template: '<button :class="[$attrs.class]" :disabled="disabled"><slot /></button>',
  },
  UiCheckbox: {
    name: 'UiCheckbox',
    props: ['modelValue', 'indeterminate'],
    emits: ['update:modelValue'],
    template: '<input type="checkbox" />',
  },
  UiPagination: {
    name: 'UiPagination',
    props: ['total', 'pageSize', 'currentPage'],
    template: '<div class="ui-pagination" />',
  },
  Toast: mockToast,
  confirm: (...args: any[]) => mockConfirm(...args),
  IconCheck: { name: 'IconCheck', template: '<span />' },
  IconCircleClose: { name: 'IconCircleClose', template: '<span />' },
}))

vi.mock('@/components/cases/CasesDetailDialog.vue', () => ({
  default: { name: 'CasesDetailDialog', props: ['modelValue', 'caseItem'], template: '<div />' },
}))
vi.mock('@/components/cases/CasesCreateDialog.vue', () => ({
  default: { name: 'CasesCreateDialog', props: ['modelValue'], template: '<div />' },
}))
vi.mock('@/components/cases/CasesPlanDialog.vue', () => ({
  default: { name: 'CasesPlanDialog', props: ['modelValue', 'cases'], template: '<div />' },
}))
vi.mock('@/components/cases/CasesAiImportDialog.vue', () => ({
  default: { name: 'CasesAiImportDialog', props: ['modelValue'], template: '<div />' },
}))

const SAMPLE_CASES: CaseItem[] = [
  {
    uuid: 'uuid-1',
    app_name: '华为商城',
    bundle_name: 'com.huawei.vmall',
    original_content: '验证商品列表',
    test_steps: '1.打开商城\n2.查看商品',
    domain: 'vmall',
    _source: 'server',
    _index: 0,
  },
  {
    uuid: 'uuid-2',
    app_name: '知乎',
    bundle_name: 'com.zhihu.android',
    original_content: '验证首页',
    test_steps: '1.打开知乎\n2.浏览首页',
    domain: '知乎',
    _source: 'server',
    _index: 1,
  },
  {
    uuid: 'uuid-3',
    app_name: '抖音',
    bundle_name: 'com.ss.android.ugc.aweme',
    original_content: '验证视频播放',
    test_steps: '1.打开抖音\n2.播放视频',
    domain: '抖音',
    _source: 'server',
    _index: 2,
  },
]

function createTestRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/cases', name: 'cases', component: CasesView },
      { path: '/tasks', name: 'tasks', component: { template: '<div>Tasks</div>' } },
    ],
  })
}

async function mountCasesView(cases: CaseItem[] = SAMPLE_CASES) {
  mockListCasesPaginated.mockResolvedValue({ items: cases, total: cases.length })
  mockListDomains.mockResolvedValue(['vmall', '知乎', '抖音'])
  mockListApps.mockResolvedValue(['华为商城', '知乎', '抖音'])

  const router = createTestRouter()
  router.push('/cases')
  await router.isReady()
  const wrapper = mount(CasesView, {
    global: { plugins: [router] },
  })
  await flushPromises()
  return { wrapper, router }
}

function enterBatchMode(wrapper: any) {
  const batchBtn = wrapper.findAll('button').find((b: any) => b.text().includes('批量选择'))
  batchBtn?.trigger('click')
}

function selectAllCases(wrapper: any) {
  const selectAllBtn = wrapper.findAll('button').find((b: any) => b.text().includes('全选'))
  selectAllBtn?.trigger('click')
}

function findButtonByText(wrapper: any, text: string) {
  return wrapper.findAll('button').find((b: any) => b.text().includes(text))
}

describe('CasesView - handleBatchExecute', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockListCasesPaginated.mockResolvedValue({ items: [], total: 0 })
    mockListDomains.mockResolvedValue([])
    mockListApps.mockResolvedValue([])
    mockGetCasesExecutionHistory.mockResolvedValue({})
  })

  it('should not call createTask when no cases are selected', async () => {
    const { wrapper } = await mountCasesView()
    enterBatchMode(wrapper)
    await flushPromises()

    const executeBtn = findButtonByText(wrapper, '直接执行')
    expect(executeBtn).toBeDefined()
    expect(executeBtn!.attributes('disabled')).toBeDefined()

    await executeBtn!.trigger('click')
    await flushPromises()

    expect(mockCreateTask).not.toHaveBeenCalled()
  })

  it('should call createTask with correct parameters when cases are selected', async () => {
    mockCreateTask.mockResolvedValue({ task_id: 'task-123' })
    const { wrapper } = await mountCasesView()

    enterBatchMode(wrapper)
    await flushPromises()

    selectAllCases(wrapper)
    await flushPromises()

    const executeBtn = findButtonByText(wrapper, '直接执行')
    await executeBtn!.trigger('click')
    await flushPromises()

    expect(mockCreateTask).toHaveBeenCalledTimes(1)
    const callArg = mockCreateTask.mock.calls[0][0]

    expect(callArg.task_name).toBe('批量执行: 3个用例')
    expect(callArg.task).toBe('1.打开商城\n2.查看商品\n1.打开知乎\n2.浏览首页\n1.打开抖音\n2.播放视频')
    expect(callArg.source_cases).toEqual(['uuid-1', 'uuid-2', 'uuid-3'])
    expect(callArg.cases).toHaveLength(3)
    expect(callArg.cases[0]).toEqual({
      uuid: 'uuid-1',
      app_name: '华为商城',
      bundle_name: 'com.huawei.vmall',
      original_content: '验证商品列表',
      test_steps: '1.打开商城\n2.查看商品',
      domain: 'vmall',
    })
  })

  it('should show success toast and navigate to tasks on success', async () => {
    mockCreateTask.mockResolvedValue({ task_id: 'task-123' })
    const { wrapper, router } = await mountCasesView()

    enterBatchMode(wrapper)
    await flushPromises()

    selectAllCases(wrapper)
    await flushPromises()

    const executeBtn = findButtonByText(wrapper, '直接执行')
    await executeBtn!.trigger('click')
    await flushPromises()

    expect(mockToast.success).toHaveBeenCalledWith('任务已提交')
    expect(router.currentRoute.value.name).toBe('tasks')
  })

  it('should show error toast when createTask fails', async () => {
    mockCreateTask.mockRejectedValue(new Error('Network error'))
    const { wrapper } = await mountCasesView()

    enterBatchMode(wrapper)
    await flushPromises()

    selectAllCases(wrapper)
    await flushPromises()

    const executeBtn = findButtonByText(wrapper, '直接执行')
    await executeBtn!.trigger('click')
    await flushPromises()

    expect(mockToast.error).toHaveBeenCalledWith('提交任务失败')
  })

  it('should exit batch mode after successful execution', async () => {
    mockCreateTask.mockResolvedValue({ task_id: 'task-123' })
    const { wrapper } = await mountCasesView()

    enterBatchMode(wrapper)
    await flushPromises()

    selectAllCases(wrapper)
    await flushPromises()

    const executeBtn = findButtonByText(wrapper, '直接执行')
    await executeBtn!.trigger('click')
    await flushPromises()

    const floatBar = wrapper.find('.float-bar')
    expect(floatBar.exists()).toBe(false)
  })

  it('should handle single case selection correctly', async () => {
    mockCreateTask.mockResolvedValue({ task_id: 'task-456' })
    const { wrapper } = await mountCasesView([SAMPLE_CASES[0]])

    enterBatchMode(wrapper)
    await flushPromises()

    selectAllCases(wrapper)
    await flushPromises()

    const executeBtn = findButtonByText(wrapper, '直接执行')
    await executeBtn!.trigger('click')
    await flushPromises()

    expect(mockCreateTask).toHaveBeenCalledTimes(1)
    const callArg = mockCreateTask.mock.calls[0][0]
    expect(callArg.task_name).toBe('批量执行: 1个用例')
    expect(callArg.task).toBe('1.打开商城\n2.查看商品')
    expect(callArg.source_cases).toEqual(['uuid-1'])
    expect(callArg.cases).toHaveLength(1)
  })

  it('should include all required fields in cases data', async () => {
    mockCreateTask.mockResolvedValue({ task_id: 'task-789' })
    const { wrapper } = await mountCasesView([SAMPLE_CASES[1]])

    enterBatchMode(wrapper)
    await flushPromises()

    selectAllCases(wrapper)
    await flushPromises()

    const executeBtn = findButtonByText(wrapper, '直接执行')
    await executeBtn!.trigger('click')
    await flushPromises()

    const caseData = mockCreateTask.mock.calls[0][0].cases[0]
    expect(caseData).toHaveProperty('uuid')
    expect(caseData).toHaveProperty('app_name')
    expect(caseData).toHaveProperty('bundle_name')
    expect(caseData).toHaveProperty('original_content')
    expect(caseData).toHaveProperty('test_steps')
    expect(caseData).toHaveProperty('domain')
  })
})
