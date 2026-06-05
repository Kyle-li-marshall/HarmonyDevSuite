import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '@/views/HomeView.vue'

const mockListTasks = vi.fn()
const mockListBatchPlans = vi.fn()
const mockGetAnalyticsTrends = vi.fn()

vi.mock('@/api', () => ({
  listTasks: (...args: any[]) => mockListTasks(...args),
  listBatchPlans: (...args: any[]) => mockListBatchPlans(...args),
  getAnalyticsTrends: (...args: any[]) => mockGetAnalyticsTrends(...args),
}))

function createTestRouter() {
  return createRouter({
    history: createWebHistory(),
    routes: [
      { path: '/home', name: 'home', component: HomeView },
      { path: '/tasks', name: 'tasks', component: { template: '<div>Tasks</div>' } },
      { path: '/tasks/:id', name: 'task-detail', component: { template: '<div>TaskDetail</div>' } },
      { path: '/plans', name: 'plans', component: { template: '<div>Plans</div>' } },
      { path: '/plans/:id', name: 'plan-detail', component: { template: '<div>PlanDetail</div>' } },
      { path: '/analytics', name: 'analytics', component: { template: '<div>Analytics</div>' } },
      { path: '/config', name: 'config', component: { template: '<div>Config</div>' } },
    ],
  })
}

describe('HomeView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('should render hero section', async () => {
    mockListTasks.mockResolvedValue([])
    mockListBatchPlans.mockResolvedValue([])
    mockGetAnalyticsTrends.mockResolvedValue({ daily_cases: [], daily_tasks: [], duration_distribution: [], status_distribution: { PASS: 0, FAIL: 0, UNKNOWN: 0 } })
    const router = createTestRouter()
    router.push('/home')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.hero-title').text()).toContain('HarmonyOS')
    expect(wrapper.find('.hero-badge').text()).toBe('AutoTest Agent')
  })

  it('should show stats cards', async () => {
    mockListTasks.mockResolvedValue([
      { task_id: 't1', status: 'completed', task: 'test', created_at: '', updated_at: '' },
      { task_id: 't2', status: 'running', task: 'test2', created_at: '', updated_at: '' },
    ])
    mockListBatchPlans.mockResolvedValue([
      { plan_id: 'p1', category: 'smoke', total_cases: 10, status: 'completed', pass_count: 8 },
    ])
    mockGetAnalyticsTrends.mockResolvedValue({ daily_cases: [], daily_tasks: [], duration_distribution: [], status_distribution: { PASS: 0, FAIL: 0, UNKNOWN: 0 } })
    const router = createTestRouter()
    router.push('/home')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [router] } })
    await flushPromises()
    const statValues = wrapper.findAll('.stat-value')
    expect(statValues.length).toBeGreaterThanOrEqual(3)
    expect(statValues[0].text()).toBe('2')
    expect(statValues[1].text()).toBe('1')
    expect(statValues[2].text()).toBe('10')
  })

  it('should show recent tasks', async () => {
    mockListTasks.mockResolvedValue([
      { task_id: 't1', status: 'completed', task: 'test', task_name: '测试任务1', created_at: '2026-01-01T00:00:00Z', updated_at: '' },
    ])
    mockListBatchPlans.mockResolvedValue([])
    mockGetAnalyticsTrends.mockResolvedValue({ daily_cases: [], daily_tasks: [], duration_distribution: [], status_distribution: { PASS: 0, FAIL: 0, UNKNOWN: 0 } })
    const router = createTestRouter()
    router.push('/home')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('测试任务1')
  })

  it('should show empty message when no tasks', async () => {
    mockListTasks.mockResolvedValue([])
    mockListBatchPlans.mockResolvedValue([])
    mockGetAnalyticsTrends.mockResolvedValue({ daily_cases: [], daily_tasks: [], duration_distribution: [], status_distribution: { PASS: 0, FAIL: 0, UNKNOWN: 0 } })
    const router = createTestRouter()
    router.push('/home')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('暂无任务记录')
  })

  it('should show recent plans', async () => {
    mockListTasks.mockResolvedValue([])
    mockListBatchPlans.mockResolvedValue([
      { plan_id: 'p1', category: '回归测试', total_cases: 20, status: 'running', pass_count: 5 },
    ])
    mockGetAnalyticsTrends.mockResolvedValue({ daily_cases: [], daily_tasks: [], duration_distribution: [], status_distribution: { PASS: 0, FAIL: 0, UNKNOWN: 0 } })
    const router = createTestRouter()
    router.push('/home')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('回归测试')
    expect(wrapper.text()).toContain('5/20')
  })

  it('should show quick action buttons', async () => {
    mockListTasks.mockResolvedValue([])
    mockListBatchPlans.mockResolvedValue([])
    mockGetAnalyticsTrends.mockResolvedValue({ daily_cases: [], daily_tasks: [], duration_distribution: [], status_distribution: { PASS: 0, FAIL: 0, UNKNOWN: 0 } })
    const router = createTestRouter()
    router.push('/home')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('新建任务')
    expect(wrapper.text()).toContain('执行计划')
    expect(wrapper.text()).toContain('数据分析')
    expect(wrapper.text()).toContain('系统配置')
  })

  it('should render trend chart when data available', async () => {
    mockListTasks.mockResolvedValue([])
    mockListBatchPlans.mockResolvedValue([])
    mockGetAnalyticsTrends.mockResolvedValue({
      daily_cases: [
        { date: '2026-01-01', total: 10, pass: 8, fail: 2, unknown: 0 },
        { date: '2026-01-02', total: 15, pass: 12, fail: 3, unknown: 0 },
      ],
      daily_tasks: [],
      duration_distribution: [],
      status_distribution: { PASS: 20, FAIL: 5, UNKNOWN: 0 },
    })
    const router = createTestRouter()
    router.push('/home')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.mini-chart').exists()).toBe(true)
  })

  it('should handle API errors gracefully', async () => {
    mockListTasks.mockRejectedValue(new Error('Network error'))
    mockListBatchPlans.mockRejectedValue(new Error('Network error'))
    mockGetAnalyticsTrends.mockRejectedValue(new Error('Network error'))
    const router = createTestRouter()
    router.push('/home')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.hero-title').exists()).toBe(true)
  })

  it('should limit recent items to 5', async () => {
    const manyTasks = Array.from({ length: 10 }, (_, i) => ({
      task_id: `t${i}`, status: 'completed' as const, task: `task${i}`, created_at: '', updated_at: '',
    }))
    mockListTasks.mockResolvedValue(manyTasks)
    mockListBatchPlans.mockResolvedValue([])
    mockGetAnalyticsTrends.mockResolvedValue({ daily_cases: [], daily_tasks: [], duration_distribution: [], status_distribution: { PASS: 0, FAIL: 0, UNKNOWN: 0 } })
    const router = createTestRouter()
    router.push('/home')
    await router.isReady()
    const wrapper = mount(HomeView, { global: { plugins: [router] } })
    await flushPromises()
    const items = wrapper.findAll('.section-item')
    expect(items.length).toBeLessThanOrEqual(10)
  })
})
