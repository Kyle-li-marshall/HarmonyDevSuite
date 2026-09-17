import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { describe, expect, it } from 'vitest'

import TaskWorkspace from '../src/components/TaskWorkspace.vue'


const i18n = createI18n({
  legacy: false,
  locale: 'en',
  messages: {
    en: {
      pipelineRun: {
        logOutput: 'Logs',
        events: 'Events',
        trace: 'Trace',
        subagents: 'Subagents',
        gates: 'Gates',
        skills: 'Skills',
        testReport: 'Test Report',
        artifacts: 'Outputs',
        executionAgent: 'Execution Agent',
        sidebarCollapse: 'Collapse',
        sidebarExpand: 'Expand',
      },
      pipeline: {
        selectNode: 'Select node',
        autoScroll: 'Auto scroll',
      },
    },
  },
})

describe('TaskWorkspace', () => {
  it('switches generic node views and preserves their stable order', async () => {
    const wrapper = mount(TaskWorkspace, {
      props: {
        activeTab: 'log',
        unreadLogs: 2,
        activeNodeId: 'analyze',
        autoScroll: true,
        showSidebar: false,
        sidebarCollapsed: false,
        agentName: 'DevEco Code',
      },
      slots: { default: '<div>workspace content</div>' },
      global: { plugins: [i18n] },
    })

    expect(
      wrapper.findAll('[data-tab]').map(tab => tab.attributes('data-tab')),
    ).toEqual(['log', 'event', 'trace', 'agent', 'gate', 'skill', 'artifact'])
    expect(wrapper.get('[data-testid="task-agent-badge"]').text())
      .toBe('Execution Agent · DevEco Code')
    await wrapper.get('[data-tab="gate"]').trigger('click')
    expect(wrapper.emitted('update:activeTab')?.at(-1)).toEqual(['gate'])
    expect(wrapper.text()).toContain('workspace content')
  })

  it('places the declarative test report tab before outputs when present', async () => {
    const wrapper = mount(TaskWorkspace, {
      props: {
        activeTab: 'log',
        unreadLogs: 0,
        activeNodeId: 'case-exec',
        autoScroll: true,
        showSidebar: false,
        sidebarCollapsed: false,
        showTestReport: true,
      },
      slots: { default: '<div>workspace content</div>' },
      global: { plugins: [i18n] },
    })

    expect(
      wrapper.findAll('[data-tab]').map(tab => tab.attributes('data-tab')),
    ).toEqual([
      'log',
      'event',
      'trace',
      'agent',
      'gate',
      'skill',
      'test-report',
      'artifact',
    ])
    expect(wrapper.get('[data-tab="test-report"]').text())
      .toContain('Test Report')

    await wrapper.get('[data-tab="test-report"]').trigger('click')
    expect(wrapper.emitted('update:activeTab')?.at(-1)).toEqual(['test-report'])
  })

  it('exposes a stable sidebar extension slot', () => {
    const wrapper = mount(TaskWorkspace, {
      props: {
        activeTab: 'log',
        unreadLogs: 0,
        activeNodeId: null,
        autoScroll: false,
        showSidebar: true,
        sidebarCollapsed: false,
      },
      slots: { sidebar: '<div data-testid="special-sidebar">Device</div>' },
      global: { plugins: [i18n] },
    })

    expect(wrapper.get('[data-testid="special-sidebar"]').text()).toBe('Device')
  })
})
