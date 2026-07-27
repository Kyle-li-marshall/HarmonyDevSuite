import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { describe, expect, it } from 'vitest'

import TaskHeaderActions from '../src/components/TaskHeaderActions.vue'


const i18n = createI18n({
  legacy: false,
  locale: 'en',
  messages: {
    en: {
      common: {
        live: 'Live',
        reconnecting: 'Reconnecting',
        offline: 'Offline',
        refresh: 'Refresh',
        cancel: 'Cancel',
      },
      pipelineRun: {
        testCases: 'Test cases',
        fromFailedResume: 'Resume',
      },
      testReport: { title: 'Report' },
      testExecution: { title: 'Execute' },
    },
  },
})

describe('TaskHeaderActions', () => {
  it('renders state-driven actions in stable order and emits intent', async () => {
    const wrapper = mount(TaskHeaderActions, {
      props: {
        scenarioName: 'Static flow',
        taskId: 'task-1',
        liveStatus: 'failed',
        connected: false,
        statusLabel: 'Failed',
        statusStyle: { bg: 'red', text: 'white' },
        canResume: true,
        resuming: false,
        hasTestControls: true,
        hasTestExecution: true,
      },
      global: { plugins: [i18n] },
    })

    expect(
      wrapper.findAll('[data-action]').map(item => item.attributes('data-action')),
    ).toEqual(['refresh', 'intents', 'report', 'execution', 'resume'])

    await wrapper.get('[data-action="report"]').trigger('click')
    await wrapper.get('[data-action="resume"]').trigger('click')
    expect(wrapper.emitted('report')).toHaveLength(1)
    expect(wrapper.emitted('resume')).toHaveLength(1)
  })

  it('offers cancellation only for active task states', () => {
    const wrapper = mount(TaskHeaderActions, {
      props: {
        scenarioName: 'Static flow',
        taskId: 'task-1',
        liveStatus: 'running',
        connected: true,
        statusLabel: 'Running',
        statusStyle: { bg: 'blue', text: 'white' },
        canResume: false,
        resuming: false,
        hasTestControls: false,
        hasTestExecution: false,
      },
      global: { plugins: [i18n] },
    })

    expect(wrapper.find('[data-action="cancel"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('Live')
  })
})
