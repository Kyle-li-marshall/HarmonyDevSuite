import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import HomeView from '@/views/HomeView.vue'
import TaskView from '@/views/TaskView.vue'
import NotFoundView from '@/views/NotFoundView.vue'

vi.mock('@/api', () => ({
  listTasks: vi.fn().mockResolvedValue([]),
  listTasksPaginated: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  listBatchPlans: vi.fn().mockResolvedValue([]),
  getAnalyticsTrends: vi.fn().mockResolvedValue({
    daily_cases: [],
    daily_tasks: [],
    duration_distribution: [],
    status_distribution: { PASS: 0, FAIL: 0, UNKNOWN: 0 },
  }),
}))

vi.mock('@/ui', () => ({
  UiButton: { name: 'UiButton', props: ['type', 'size', 'loading', 'disabled', 'text'], template: '<button :class="[$attrs.class]"><slot /></button>' },
  UiInput: { name: 'UiInput', props: ['modelValue'], emits: ['update:modelValue'], template: '<input />' },
  UiCheckbox: { name: 'UiCheckbox', template: '<div class="ui-checkbox" />' },
  UiModal: { name: 'UiModal', props: ['modelValue'], template: '<div v-if="modelValue"><slot /></div>' },
  UiPagination: { name: 'UiPagination', template: '<div />' },
  Toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
  confirm: vi.fn().mockResolvedValue(true),
  IconHome: { name: 'IconHome', template: '<i />' },
  IconDocument: { name: 'IconDocument', template: '<i />' },
  IconFolder: { name: 'IconFolder', template: '<i />' },
  IconList: { name: 'IconList', template: '<i />' },
  IconSetting: { name: 'IconSetting', template: '<i />' },
  IconMonitor: { name: 'IconMonitor', template: '<i />' },
  IconPlus: { name: 'IconPlus', template: '<i />' },
}))

function createFullRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', redirect: '/home' },
      { path: '/home', name: 'home', component: HomeView },
      { path: '/tasks', name: 'tasks', component: TaskView },
      { path: '/tasks/:id', name: 'task-detail', component: { template: '<div>TaskDetail</div>' } },
      { path: '/cases', name: 'cases', component: { template: '<div>Cases</div>' } },
      { path: '/plans', name: 'plans', component: { template: '<div>Plans</div>' } },
      { path: '/plans/:id', name: 'plan-detail', component: { template: '<div>PlanDetail</div>' } },
      { path: '/analytics', name: 'analytics', component: { template: '<div>Analytics</div>' } },
      { path: '/devices', name: 'devices', component: { template: '<div>Devices</div>' } },
      { path: '/config', name: 'config', component: { template: '<div>Config</div>' } },
      { path: '/:pathMatch(.*)*', name: 'not-found', component: NotFoundView },
    ],
  })
}

describe('Router Integration', () => {
  it('should redirect / to /home', async () => {
    const router = createFullRouter()
    router.push('/')
    await router.isReady()
    expect(router.currentRoute.value.path).toBe('/home')
  })

  it('should navigate to /home', async () => {
    const router = createFullRouter()
    router.push('/home')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('home')
  })

  it('should navigate to /tasks', async () => {
    const router = createFullRouter()
    router.push('/tasks')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('tasks')
  })

  it('should navigate to /cases', async () => {
    const router = createFullRouter()
    router.push('/cases')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('cases')
  })

  it('should navigate to /plans', async () => {
    const router = createFullRouter()
    router.push('/plans')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('plans')
  })

  it('should navigate to /analytics', async () => {
    const router = createFullRouter()
    router.push('/analytics')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('analytics')
  })

  it('should navigate to /devices', async () => {
    const router = createFullRouter()
    router.push('/devices')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('devices')
  })

  it('should navigate to /config', async () => {
    const router = createFullRouter()
    router.push('/config')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('config')
  })

  it('should match catch-all route for unknown paths', async () => {
    const router = createFullRouter()
    router.push('/this-page-does-not-exist')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('not-found')
  })

  it('should match catch-all for deeply nested unknown paths', async () => {
    const router = createFullRouter()
    router.push('/a/b/c/d')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('not-found')
  })

  it('should render NotFoundView for unknown routes', async () => {
    const router = createFullRouter()
    router.push('/nonexistent')
    await router.isReady()
    const wrapper = mount(NotFoundView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.not-found-page').exists()).toBe(true)
    expect(wrapper.find('.not-found-code').text()).toBe('404')
  })
})
