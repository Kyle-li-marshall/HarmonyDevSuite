import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import TaskView from '@/views/TaskView.vue'

const {
  mockListTasks,
  mockListTasksPaginated,
  mockCreateTask,
  mockDeleteTask,
  mockCancelTask,
  mockBatchDeleteTasks,
  mockConfirm,
  mockToast,
} = vi.hoisted(() => ({
  mockListTasks: vi.fn().mockResolvedValue([]),
  mockListTasksPaginated: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  mockCreateTask: vi.fn(),
  mockDeleteTask: vi.fn(),
  mockCancelTask: vi.fn(),
  mockBatchDeleteTasks: vi.fn(),
  mockConfirm: vi.fn().mockResolvedValue(true),
  mockToast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

vi.mock('@/api', () => ({
  listTasks: (...args: any[]) => mockListTasks(...args),
  listTasksPaginated: (...args: any[]) => mockListTasksPaginated(...args),
  createTask: (...args: any[]) => mockCreateTask(...args),
  deleteTask: (...args: any[]) => mockDeleteTask(...args),
  cancelTask: (...args: any[]) => mockCancelTask(...args),
  batchDeleteTasks: (...args: any[]) => mockBatchDeleteTasks(...args),
}))

vi.mock('@/ui', () => ({
  UiButton: {
    name: 'UiButton',
    props: ['type', 'size', 'loading', 'disabled', 'text'],
    template: '<button :class="[$attrs.class]" :disabled="disabled"><slot /></button>',
  },
  UiInput: {
    name: 'UiInput',
    props: ['modelValue', 'type', 'rows', 'placeholder'],
    emits: ['update:modelValue'],
    template: '<input />',
  },
  UiCheckbox: {
    name: 'UiCheckbox',
    props: ['modelValue'],
    template: '<div class="ui-checkbox" />',
  },
  UiModal: {
    name: 'UiModal',
    props: ['modelValue', 'width', 'closeOnClickModal'],
    emits: ['update:modelValue', 'close'],
    template: '<div v-if="modelValue" class="ui-modal"><slot name="header" /><slot /><slot name="footer" /></div>',
  },
  UiPagination: {
    name: 'UiPagination',
    props: ['total', 'pageSize', 'currentPage'],
    template: '<div class="ui-pagination" />',
  },
  Toast: mockToast,
  confirm: (...args: any[]) => mockConfirm(...args),
}))

function createTestRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/tasks', name: 'tasks', component: TaskView },
      { path: '/tasks/:id', name: 'task-detail', component: { template: '<div>TaskDetail</div>' } },
    ],
  })
}

async function mountTaskView() {
  const router = createTestRouter()
  router.push('/tasks')
  await router.isReady()
  const wrapper = mount(TaskView, {
    global: { plugins: [router] },
  })
  await flushPromises()
  return wrapper
}

describe('TaskView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockListTasks.mockResolvedValue([])
    mockListTasksPaginated.mockResolvedValue({ items: [], total: 0 })
  })

  it('should render task page', async () => {
    const wrapper = await mountTaskView()
    expect(wrapper.find('.task-page').exists()).toBe(true)
  })

  it('should render page title', async () => {
    const wrapper = await mountTaskView()
    expect(wrapper.find('.page-title').text()).toBe('任务管理')
  })

  it('should render search bar', async () => {
    const wrapper = await mountTaskView()
    expect(wrapper.find('.search-bar').exists()).toBe(true)
  })

  it('should render type filter row', async () => {
    const wrapper = await mountTaskView()
    expect(wrapper.find('.type-filter-row').exists()).toBe(true)
  })

  it('should render stats cards', async () => {
    const wrapper = await mountTaskView()
    expect(wrapper.find('.stats-row').exists()).toBe(true)
    const statCards = wrapper.findAll('.stat-card')
    expect(statCards.length).toBe(5)
  })

  it('should render create task button', async () => {
    const wrapper = await mountTaskView()
    expect(wrapper.find('.create-btn').exists()).toBe(true)
    expect(wrapper.find('.create-btn').text()).toContain('新建任务')
  })

  it('should show empty state when no tasks', async () => {
    const wrapper = await mountTaskView()
    expect(wrapper.find('.empty-state').exists()).toBe(true)
    expect(wrapper.text()).toContain('暂无测试任务')
  })

  it('should render task table when tasks exist', async () => {
    const tasks = [
      { task_id: 't1', task: '打开设置', task_name: '测试1', status: 'completed', created_at: '2026-01-01T00:00:00Z', updated_at: '', pass_count: 3, total_cases: 5 },
      { task_id: 't2', task: '打开微信', task_name: '测试2', status: 'running', created_at: '2026-01-02T00:00:00Z', updated_at: '' },
      { task_id: 't3', task: '打开相册', task_name: '测试3', status: 'failed', created_at: '2026-01-03T00:00:00Z', updated_at: '', pass_count: 0, total_cases: 3 },
    ]
    mockListTasksPaginated.mockResolvedValue({ items: tasks, total: 3 })
    mockListTasks.mockResolvedValue(tasks)
    const wrapper = await mountTaskView()
    expect(wrapper.find('.task-table').exists()).toBe(true)
    const rows = wrapper.findAll('tbody tr')
    expect(rows.length).toBe(3)
  })

  it('should display status badges correctly', async () => {
    const tasks = [
      { task_id: 't1', task: 'test1', status: 'completed', created_at: '2026-01-01T00:00:00Z', updated_at: '', pass_count: 5, total_cases: 5 },
      { task_id: 't2', task: 'test2', status: 'running', created_at: '2026-01-02T00:00:00Z', updated_at: '' },
      { task_id: 't3', task: 'test3', status: 'pending', created_at: '2026-01-03T00:00:00Z', updated_at: '' },
    ]
    mockListTasksPaginated.mockResolvedValue({ items: tasks, total: 3 })
    mockListTasks.mockResolvedValue(tasks)
    const wrapper = await mountTaskView()
    expect(wrapper.find('.badge-completed').exists()).toBe(true)
    expect(wrapper.find('.badge-running').exists()).toBe(true)
    expect(wrapper.find('.badge-pending').exists()).toBe(true)
  })

  it('should show pass rate for tasks with cases', async () => {
    const tasks = [
      { task_id: 't1', task: 'test', status: 'completed', created_at: '2026-01-01T00:00:00Z', updated_at: '', pass_count: 8, total_cases: 10 },
    ]
    mockListTasksPaginated.mockResolvedValue({ items: tasks, total: 1 })
    mockListTasks.mockResolvedValue(tasks)
    const wrapper = await mountTaskView()
    expect(wrapper.find('.rate-cell').exists()).toBe(true)
    expect(wrapper.find('.rate-text').text()).toBe('8/10')
    expect(wrapper.find('.rate-pct').text()).toBe('80%')
  })

  it('should update stats counts based on task data', async () => {
    const tasks = [
      { task_id: 't1', task: 'test1', status: 'completed', created_at: '', updated_at: '' },
      { task_id: 't2', task: 'test2', status: 'completed', created_at: '', updated_at: '' },
      { task_id: 't3', task: 'test3', status: 'running', created_at: '', updated_at: '' },
      { task_id: 't4', task: 'test4', status: 'failed', created_at: '', updated_at: '' },
    ]
    mockListTasksPaginated.mockResolvedValue({ items: tasks, total: 4 })
    mockListTasks.mockResolvedValue(tasks)
    const wrapper = await mountTaskView()
    const statValues = wrapper.findAll('.stat-value')
    expect(statValues[0].text()).toBe('4')
    expect(statValues[1].text()).toBe('1')
    expect(statValues[2].text()).toBe('0')
    expect(statValues[3].text()).toBe('2')
    expect(statValues[4].text()).toBe('1')
  })

  it('should handle API errors gracefully', async () => {
    mockListTasksPaginated.mockRejectedValue(new Error('Network error'))
    mockListTasks.mockRejectedValue(new Error('Network error'))
    const wrapper = await mountTaskView()
    expect(wrapper.find('.task-page').exists()).toBe(true)
  })
})
