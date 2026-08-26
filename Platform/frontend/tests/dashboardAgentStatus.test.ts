import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it, vi } from 'vitest'

import DashboardView from '../src/views/DashboardView.vue'

vi.mock('../src/api', () => ({
  getTasks: vi.fn(async () => ({ data: [] })),
  getScenarioGroups: vi.fn(async () => ({ data: [] })),
}))

const AgentStatusBarStub = {
  name: 'AgentStatusBar',
  props: ['selectedAgent'],
  emits: ['select'],
  template: '<button data-testid="agent-status" @click="$emit(\'select\', \'deveco-coder\')">{{ selectedAgent }}</button>',
}

const ScenarioSelectViewStub = {
  name: 'ScenarioSelectView',
  props: ['preferredAgent'],
  emits: ['agent-selected', 'closed'],
  template: '<div data-testid="scenario-config">{{ preferredAgent }}</div>',
}

describe('Dashboard Agent status integration', () => {
  it('shows the existing Agent environment panel and shares its selection with scenario configuration', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', name: 'dashboard', component: DashboardView }],
    })
    const i18n = createI18n({ legacy: false, locale: 'zh', messages: { zh: {} } })
    await router.push('/')
    await router.isReady()

    const wrapper = mount(DashboardView, {
      global: {
        plugins: [router, i18n],
        stubs: {
          AgentStatusBar: AgentStatusBarStub,
          ScenarioSelectView: ScenarioSelectViewStub,
        },
      },
    })
    await flushPromises()

    expect(wrapper.get('[data-testid="agent-status"]').text()).toBe('opencode')
    expect(wrapper.get('[data-testid="scenario-config"]').text()).toBe('opencode')

    await wrapper.get('[data-testid="agent-status"]').trigger('click')

    expect(wrapper.get('[data-testid="scenario-config"]').text()).toBe('deveco-coder')
    wrapper.unmount()
  })
})
