// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import AgentStatusBar from '../src/components/AgentStatusBar.vue'
import { getAgentStatusAll } from '../src/api'

vi.mock('../src/api', () => ({
  getAgentStatusAll: vi.fn(),
  installAgent: vi.fn(),
  validateAgent: vi.fn(),
}))

const opencode = {
  agent_type: 'opencode',
  installed: true,
  ready: true,
  version: '1.0',
  path: '/usr/bin/opencode',
  error: null,
} as const

function mountStatusBar() {
  return mount(AgentStatusBar, {
    props: { selectedAgent: 'copilot' },
    global: { stubs: { ElButton: { template: '<button><slot /></button>' } } },
  })
}

describe('agent status bar', () => {
  beforeEach(() => vi.resetAllMocks())

  it('does not report an agent omitted by an older backend as uninstalled', async () => {
    vi.mocked(getAgentStatusAll).mockResolvedValueOnce({ data: [opencode] } as never)
    const wrapper = mountStatusBar()
    await flushPromises()

    const copilot = wrapper.findAll('.cursor-pointer').find(el => el.text().includes('GitHub Copilot CLI'))!
    expect(copilot.text()).toContain('Status unknown')
    expect(copilot.text()).toContain('Restart the backend')
    expect(copilot.text()).not.toContain('Install')
    expect(wrapper.text()).toContain('Ready')
    wrapper.unmount()
  })

  it('does not report agents as uninstalled when the status request fails', async () => {
    vi.mocked(getAgentStatusAll).mockRejectedValueOnce(new Error('offline'))
    const wrapper = mountStatusBar()
    await flushPromises()

    expect(wrapper.text()).toContain('Failed to check agent status')
    expect(wrapper.text()).not.toContain('Not Found')
    expect(wrapper.text()).not.toContain('Install')
    expect(wrapper.emitted('status-updated')?.[0]).toEqual([[]])
    wrapper.unmount()
  })

  it('shows DSH as ready when the backend reports it', async () => {
    vi.mocked(getAgentStatusAll).mockResolvedValueOnce({
      data: [{ ...opencode, agent_type: 'dsh', path: '/usr/bin/dsh' }],
    } as never)
    const wrapper = mountStatusBar()
    await flushPromises()

    const dsh = wrapper.findAll('.cursor-pointer').find(el => el.text().includes('DeepSeek Harness'))!
    expect(dsh.text()).toContain('Ready')
    expect(dsh.text()).toContain('/usr/bin/dsh')
    wrapper.unmount()
  })
})
