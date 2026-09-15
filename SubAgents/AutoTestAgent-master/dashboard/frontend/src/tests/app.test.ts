import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createRouter, createWebHistory } from 'vue-router'
import App from '@/App.vue'

vi.mock('@/composables/useWebSocket', () => ({
  useWebSocket: () => ({
    connected: { value: true },
    on: vi.fn(),
    notify: vi.fn(),
  }),
}))

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/home', name: 'home', component: { template: '<div>Home</div>' } },
    { path: '/tasks', name: 'tasks', component: { template: '<div>Tasks</div>' } },
    { path: '/cases', name: 'cases', component: { template: '<div>Cases</div>' } },
    { path: '/plans', name: 'plans', component: { template: '<div>Plans</div>' } },
    { path: '/analytics', name: 'analytics', component: { template: '<div>Analytics</div>' } },
    { path: '/devices', name: 'devices', component: { template: '<div>Devices</div>' } },
    { path: '/prompts', name: 'prompts', component: { template: '<div>Prompts</div>' } },
    { path: '/config', name: 'config', component: { template: '<div>Config</div>' } },
  ],
})

describe('App.vue', () => {
  it('should render sidebar with all nav items', async () => {
    router.push('/home')
    await router.isReady()

    const wrapper = mount(App, {
      global: { plugins: [router] },
    })

    const navItems = wrapper.findAll('.nav-item')
    expect(navItems.length).toBe(8)

    const navHrefs = navItems.map(item => item.attributes('href'))
    expect(navHrefs).toContain('/home')
    expect(navHrefs).toContain('/tasks')
    expect(navHrefs).toContain('/cases')
    expect(navHrefs).toContain('/plans')
    expect(navHrefs).toContain('/analytics')
    expect(navHrefs).toContain('/devices')
    expect(navHrefs).toContain('/prompts')
    expect(navHrefs).toContain('/config')
  })

  it('should render brand area', async () => {
    router.push('/home')
    await router.isReady()

    const wrapper = mount(App, {
      global: { plugins: [router] },
    })

    expect(wrapper.find('.brand-mark').text()).toBe('AT')
    expect(wrapper.find('.brand-text').text()).toBe('AutoTest')
  })

  it('nav item routes should match router registered paths', async () => {
    router.push('/home')
    await router.isReady()

    const wrapper = mount(App, {
      global: { plugins: [router] },
    })

    const navHrefs = wrapper.findAll('.nav-item')
      .map(item => item.attributes('href'))
      .filter(Boolean)

    const routerPaths = router.getRoutes()
      .filter(r => r.name && r.path !== '/')
      .map(r => r.path)

    navHrefs.forEach(navRoute => {
      expect(routerPaths).toContain(navRoute)
    })
  })
})
