import { describe, it, expect } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import NotFoundView from '@/views/NotFoundView.vue'
import HomeView from '@/views/HomeView.vue'

function createTestRouter(initialPath: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/home', name: 'home', component: HomeView },
      { path: '/:pathMatch(.*)*', name: 'not-found', component: NotFoundView },
    ],
  })
  router.push(initialPath)
  return router
}

describe('NotFoundView', () => {
  it('should render 404 page for unknown route', async () => {
    const router = createTestRouter('/this-page-does-not-exist')
    await router.isReady()
    const wrapper = mount(NotFoundView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.not-found-page').exists()).toBe(true)
  })

  it('should display 404 code', async () => {
    const router = createTestRouter('/nonexistent/path')
    await router.isReady()
    const wrapper = mount(NotFoundView, { global: { plugins: [router] } })
    expect(wrapper.find('.not-found-code').text()).toBe('404')
  })

  it('should display page not found title', async () => {
    const router = createTestRouter('/random-invalid-route')
    await router.isReady()
    const wrapper = mount(NotFoundView, { global: { plugins: [router] } })
    expect(wrapper.find('.not-found-title').text()).toBe('页面未找到')
  })

  it('should display description text', async () => {
    const router = createTestRouter('/unknown')
    await router.isReady()
    const wrapper = mount(NotFoundView, { global: { plugins: [router] } })
    expect(wrapper.find('.not-found-desc').text()).toContain('不存在')
  })

  it('should have return to home link', async () => {
    const router = createTestRouter('/unknown-page')
    await router.isReady()
    const wrapper = mount(NotFoundView, { global: { plugins: [router] } })
    const link = wrapper.find('.not-found-link')
    expect(link.exists()).toBe(true)
    expect(link.text()).toContain('返回首页')
    expect(link.attributes('href')).toBe('/home')
  })

  it('should navigate to home when clicking return link', async () => {
    const router = createTestRouter('/unknown-page')
    await router.isReady()
    const wrapper = mount(NotFoundView, { global: { plugins: [router] } })
    await flushPromises()
    await wrapper.find('.not-found-link').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/home')
  })
})
