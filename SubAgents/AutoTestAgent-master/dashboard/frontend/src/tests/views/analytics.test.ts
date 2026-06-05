import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createWebHistory } from 'vue-router'
import AnalyticsView from '@/views/AnalyticsView.vue'

const mockGetAnalyticsOverview = vi.fn()
const mockGetAnalyticsTrends = vi.fn()
const mockGetErrorAggregation = vi.fn()

vi.mock('@/api', () => ({
  getAnalyticsOverview: (...args: any[]) => mockGetAnalyticsOverview(...args),
  getAnalyticsTrends: (...args: any[]) => mockGetAnalyticsTrends(...args),
  getErrorAggregation: (...args: any[]) => mockGetErrorAggregation(...args),
}))

const defaultOverview = {
  total_tasks: 100,
  completed_tasks: 90,
  failed_tasks: 10,
  total_plans: 5,
  total_cases_executed: 500,
  total_pass: 400,
  total_fail: 80,
  pass_rate: 80,
  avg_duration: 65.5,
}

const defaultTrends = {
  daily_tasks: [
    { date: '2026-01-01', total: 10, completed: 8, failed: 2 },
    { date: '2026-01-02', total: 15, completed: 12, failed: 3 },
  ],
  daily_cases: [
    { date: '2026-01-01', total: 50, pass: 40, fail: 8, unknown: 2 },
    { date: '2026-01-02', total: 60, pass: 48, fail: 10, unknown: 2 },
  ],
  duration_distribution: [
    { label: '<30s', count: 15 },
    { label: '30s-1m', count: 25 },
    { label: '1-2m', count: 30 },
    { label: '2-5m', count: 20 },
    { label: '5-10m', count: 8 },
    { label: '>10m', count: 2 },
  ],
  status_distribution: { PASS: 400, FAIL: 80, UNKNOWN: 20 },
}

const defaultErrors = {
  total_failures: 80,
  error_groups: 5,
  errors: [
    {
      reason: 'Timeout exceeded',
      count: 30,
      percentage: 37.5,
      occurrences: [
        { plan_id: 'p1', task_id: null, category: 'smoke', case_name: 'test1', exec_index: 0, start_time: '2026-01-01', reason: 'Timeout exceeded' },
      ],
    },
    {
      reason: 'Element not found',
      count: 20,
      percentage: 25,
      occurrences: [],
    },
  ],
}

function createTestRouter() {
  return createRouter({
    history: createWebHistory(),
    routes: [
      { path: '/analytics', name: 'analytics', component: AnalyticsView },
      { path: '/tasks/:id', name: 'task-detail', component: { template: '<div>TaskDetail</div>' } },
      { path: '/plans/:id', name: 'plan-detail', component: { template: '<div>PlanDetail</div>' } },
    ],
  })
}

describe('AnalyticsView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('should render page title', async () => {
    mockGetAnalyticsOverview.mockResolvedValue(defaultOverview)
    mockGetAnalyticsTrends.mockResolvedValue(defaultTrends)
    mockGetErrorAggregation.mockResolvedValue(defaultErrors)
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.page-title').text()).toBe('数据分析')
  })

  it('should show loading state initially', async () => {
    mockGetAnalyticsOverview.mockImplementation(() => new Promise(() => {}))
    mockGetAnalyticsTrends.mockImplementation(() => new Promise(() => {}))
    mockGetErrorAggregation.mockImplementation(() => new Promise(() => {}))
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.loading-state').exists()).toBe(true)
  })

  it('should show overview cards', async () => {
    mockGetAnalyticsOverview.mockResolvedValue(defaultOverview)
    mockGetAnalyticsTrends.mockResolvedValue(defaultTrends)
    mockGetErrorAggregation.mockResolvedValue(defaultErrors)
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('总执行用例')
    expect(wrapper.text()).toContain('整体通过率')
    expect(wrapper.text()).toContain('平均耗时')
    expect(wrapper.text()).toContain('失败总数')
  })

  it('should display total cases executed', async () => {
    mockGetAnalyticsOverview.mockResolvedValue(defaultOverview)
    mockGetAnalyticsTrends.mockResolvedValue(defaultTrends)
    mockGetErrorAggregation.mockResolvedValue(defaultErrors)
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('500')
  })

  it('should display pass rate', async () => {
    mockGetAnalyticsOverview.mockResolvedValue(defaultOverview)
    mockGetAnalyticsTrends.mockResolvedValue(defaultTrends)
    mockGetErrorAggregation.mockResolvedValue(defaultErrors)
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('80%')
  })

  it('should render trend chart', async () => {
    mockGetAnalyticsOverview.mockResolvedValue(defaultOverview)
    mockGetAnalyticsTrends.mockResolvedValue(defaultTrends)
    mockGetErrorAggregation.mockResolvedValue(defaultErrors)
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.line-chart').exists()).toBe(true)
    expect(wrapper.text()).toContain('用例执行趋势')
  })

  it('should render duration distribution', async () => {
    mockGetAnalyticsOverview.mockResolvedValue(defaultOverview)
    mockGetAnalyticsTrends.mockResolvedValue(defaultTrends)
    mockGetErrorAggregation.mockResolvedValue(defaultErrors)
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('执行时长分布')
    expect(wrapper.text()).toContain('<30s')
    expect(wrapper.text()).toContain('30s-1m')
  })

  it('should render status distribution', async () => {
    mockGetAnalyticsOverview.mockResolvedValue(defaultOverview)
    mockGetAnalyticsTrends.mockResolvedValue(defaultTrends)
    mockGetErrorAggregation.mockResolvedValue(defaultErrors)
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('结果分布')
  })

  it('should render error aggregation', async () => {
    mockGetAnalyticsOverview.mockResolvedValue(defaultOverview)
    mockGetAnalyticsTrends.mockResolvedValue(defaultTrends)
    mockGetErrorAggregation.mockResolvedValue(defaultErrors)
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('Timeout exceeded')
    expect(wrapper.text()).toContain('Element not found')
  })

  it('should handle empty data gracefully', async () => {
    mockGetAnalyticsOverview.mockResolvedValue({ ...defaultOverview, total_cases_executed: 0, pass_rate: 0 })
    mockGetAnalyticsTrends.mockResolvedValue({
      daily_tasks: [],
      daily_cases: [],
      duration_distribution: [],
      status_distribution: { PASS: 0, FAIL: 0, UNKNOWN: 0 },
    })
    mockGetErrorAggregation.mockResolvedValue({ total_failures: 0, error_groups: 0, errors: [] })
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.page-title').exists()).toBe(true)
  })

  it('should handle API errors gracefully', async () => {
    mockGetAnalyticsOverview.mockRejectedValue(new Error('Failed'))
    mockGetAnalyticsTrends.mockRejectedValue(new Error('Failed'))
    mockGetErrorAggregation.mockRejectedValue(new Error('Failed'))
    const router = createTestRouter()
    router.push('/analytics')
    await router.isReady()
    const wrapper = mount(AnalyticsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.page-title').exists()).toBe(true)
  })
})
