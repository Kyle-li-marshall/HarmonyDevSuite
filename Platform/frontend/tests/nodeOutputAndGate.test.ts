import { mount, flushPromises } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { afterEach, describe, expect, it, vi } from 'vitest'

import NodeGatePanel from '../src/components/NodeGatePanel.vue'
import NodeOutputBrowser from '../src/components/NodeOutputBrowser.vue'
import type { TaskArtifact } from '../src/types'


const i18n = createI18n({
  legacy: false,
  locale: 'en',
  messages: {
    en: {
      pipelineRun: {
        refresh: 'Refresh',
        artifactDirLabel: 'Directory',
        artifactCollapse: 'Collapse',
        artifactShowMore: 'Show {count}',
        artifactDownload: 'Download',
        artifactOpenNew: 'Open',
        artifactSelectFileHint: 'Select output',
        loadingHint: 'Loading',
        artifactBinaryTitle: 'Binary',
        artifactBinaryDesc: 'Download it',
        previewFailed: 'Preview failed',
        gateEmpty: 'No gates',
        gatePassed: 'Passed',
        gateFailed: 'Failed',
        gateUnknown: 'Unknown',
      },
    },
  },
})

const resultArtifact: TaskArtifact = {
  node_id: 'analyze',
  label: 'Result',
  path: 'nodes/analyze/outputs/result.json',
  name: 'result.json',
  size: 13,
  modified_at: 1,
  type: 'data',
  platform: 'common',
  is_text: true,
  is_directory: false,
  origin: 'current',
  is_current: true,
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('generic node output and gate components', () => {
  it('selects and previews a declared JSON output', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      text: async () => '{"passed":true}',
    }))
    const wrapper = mount(NodeOutputBrowser, {
      props: {
        taskId: 'task-1',
        nodeId: 'analyze',
        artifacts: [resultArtifact],
        loading: false,
        title: 'Outputs',
        emptyText: 'No outputs',
        selectedPath: null,
      },
      global: { plugins: [i18n] },
    })

    await wrapper.get('.output-row').trigger('click')
    expect(wrapper.emitted('update:selectedPath')?.at(-1)).toEqual([
      resultArtifact.path,
    ])
    await wrapper.setProps({ selectedPath: resultArtifact.path })
    await flushPromises()

    expect(wrapper.text()).toContain('result.json')
    expect(wrapper.find('pre').text()).toContain('"passed": true')
  })

  it('shows nested artifacts as collapsible directory rows', async () => {
    const screenshotArtifact: TaskArtifact = {
      ...resultArtifact,
      label: 'Android screenshot',
      path: 'nodes/analyze/outputs/evidence/snapshots/page_0001/screenshot.png',
      name: 'screenshot.png',
      type: 'image',
      is_text: false,
    }
    const wrapper = mount(NodeOutputBrowser, {
      props: {
        taskId: 'task-1',
        nodeId: 'analyze',
        artifacts: [resultArtifact, screenshotArtifact],
        loading: false,
        title: 'Outputs',
        emptyText: 'No outputs',
        selectedPath: screenshotArtifact.path,
      },
      global: { plugins: [i18n] },
    })
    await flushPromises()

    expect(wrapper.get('[data-tree-path="outputs"]').attributes('aria-expanded'))
      .toBe('true')
    expect(wrapper.get('[data-tree-path="outputs/evidence/snapshots/page_0001"]'))
      .toBeTruthy()
    expect(wrapper.get(`[data-artifact-path="${screenshotArtifact.path}"]`).classes())
      .toContain('active')

    await wrapper.get('[data-tree-path="outputs"]').trigger('click')
    expect(wrapper.find('[data-tree-path="outputs/evidence"]').exists()).toBe(false)
  })

  it('renders a report-only preview without the artifact directory list', async () => {
    const reportArtifact: TaskArtifact = {
      ...resultArtifact,
      label: 'test_report',
      path: 'nodes/case-exec/outputs/autotest/index.html',
      name: 'index.html',
      type: 'report',
    }
    const wrapper = mount(NodeOutputBrowser, {
      props: {
        taskId: 'task-1',
        nodeId: 'case-exec',
        artifacts: [resultArtifact, reportArtifact],
        loading: false,
        title: 'Test Report',
        emptyText: 'No outputs',
        selectedPath: reportArtifact.path,
        showList: false,
      },
      global: { plugins: [i18n] },
    })
    await flushPromises()

    expect(wrapper.find('.output-list').exists()).toBe(false)
    expect(wrapper.find('[data-artifact-path]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Download')
    expect(wrapper.get('.node-output-browser').classes())
      .toContain('single-column')
    expect(wrapper.find('iframe').attributes('src')).toContain(
      reportArtifact.path,
    )
  })

  it('reloads the preview when the selected path changes externally', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      text: async () => '{"passed":true}',
    }))
    const reportArtifact: TaskArtifact = {
      ...resultArtifact,
      label: 'test_report',
      path: 'nodes/case-exec/outputs/autotest/index.html',
      name: 'index.html',
      type: 'report',
    }
    const wrapper = mount(NodeOutputBrowser, {
      props: {
        taskId: 'task-1',
        nodeId: 'case-exec',
        artifacts: [resultArtifact, reportArtifact],
        loading: false,
        title: 'Test Report',
        emptyText: 'No outputs',
        selectedPath: resultArtifact.path,
        showList: false,
      },
      global: { plugins: [i18n] },
    })
    await flushPromises()
    expect(wrapper.find('pre').text()).toContain('"passed": true')

    await wrapper.setProps({ selectedPath: reportArtifact.path })
    await flushPromises()

    expect(wrapper.find('iframe').attributes('src')).toContain(
      reportArtifact.path,
    )
  })

  it('renders persisted execution gate evidence', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ passed: true, exitCode: 0 }),
    }))
    const wrapper = mount(NodeGatePanel, {
      props: {
        taskId: 'task-1',
        artifacts: [
          {
            ...resultArtifact,
            label: 'Execution gate',
            name: 'execution.json',
            path: 'nodes/analyze/gates/execution.json',
          },
        ],
      },
      global: { plugins: [i18n] },
    })
    await flushPromises()

    expect(wrapper.get('.gate-card').classes()).toContain('passed')
    expect(wrapper.text()).toContain('Execution gate')
    expect(wrapper.text()).toContain('Passed')
  })
})
