import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import HomeView from '@/views/HomeView.vue'

vi.mock('@/api', () => ({
  listTasks: vi.fn().mockResolvedValue([]),
  listBatchPlans: vi.fn().mockResolvedValue([]),
  getAnalyticsTrends: vi.fn().mockResolvedValue({
    daily_cases: [],
    daily_tasks: [],
    duration_distribution: [],
    status_distribution: { PASS: 0, FAIL: 0, UNKNOWN: 0 },
  }),
}))

function createTestRouter() {
  return createRouter({
    history: createMemoryHistory(),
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

async function mountHome() {
  const router = createTestRouter()
  router.push('/home')
  await router.isReady()
  const wrapper = mount(HomeView, {
    global: { plugins: [router] },
  })
  await flushPromises()
  return wrapper
}

describe('HomeView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('should render home page', async () => {
    const wrapper = await mountHome()
    expect(wrapper.find('.home-page').exists()).toBe(true)
  })

  it('should render hero title with correct text', async () => {
    const wrapper = await mountHome()
    expect(wrapper.find('.hero-title').exists()).toBe(true)
    expect(wrapper.find('.hero-title').text()).toContain('自动化测试平台')
  })

  it('should render stats row', async () => {
    const wrapper = await mountHome()
    expect(wrapper.find('.stats-row').exists()).toBe(true)
  })

  it('should render quick actions', async () => {
    const wrapper = await mountHome()
    expect(wrapper.find('.quick-actions').exists()).toBe(true)
  })
})
