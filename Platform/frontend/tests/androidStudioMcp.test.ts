import { enableAutoUnmount, flushPromises, shallowMount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import McpLibraryView from '../src/views/McpLibraryView.vue'

const api = vi.hoisted(() => ({
  getScenarios: vi.fn(),
  getMcpAgentTargets: vi.fn(),
  getProjects: vi.fn(),
  getAndroidStudioMcpStatus: vi.fn(),
  probeAndroidStudioMcp: vi.fn(),
  installAndroidStudioMcp: vi.fn(),
}))
vi.mock('../src/api', () => api)
vi.mock('element-plus/es/components/message/index', () => ({
  ElMessage: { success: vi.fn(), warning: vi.fn(), error: vi.fn() },
}))

enableAutoUnmount(afterEach)
afterEach(() => vi.unstubAllGlobals())

const failedStatus = {
  running: false, endpoint: '', transport: 'sse', detail: '服务要求内部会话，无法验证外部连接',
  diagnostics: ['http://127.0.0.1:1234/sse：HTTP 400'],
}
const endpoint = 'http://127.0.0.1:1234/custom/mcp'

beforeEach(() => {
  api.getScenarios.mockResolvedValue({ data: [] })
  api.getMcpAgentTargets.mockResolvedValue({ data: [{ id: 'opencode', installed: true, name: 'OpenCode' }] })
  api.getProjects.mockResolvedValue({ data: [{ id: 'app', name: 'App', path: '/app', app_type: 'AOS' }] })
  api.getAndroidStudioMcpStatus.mockResolvedValue({ data: failedStatus })
  api.probeAndroidStudioMcp.mockResolvedValue({
    data: { running: true, endpoint, transport: 'streamable-http', detail: 'MCP 握手成功', diagnostics: [] },
  })
  api.installAndroidStudioMcp.mockResolvedValue({ data: { healthStatus: 'ready' } })
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      templates: [{
        id: 'android-studio', name: 'Android Studio', category: 'ide',
        description: '', transport: 'sse', tools: [], args: [], envKeys: [],
      }],
      instances: [], bindings: [],
    }),
  }))
})

async function openSetup() {
  const wrapper = shallowMount(McpLibraryView, {
    global: {
      renderStubDefaultSlot: true,
      directives: { loading: () => {} },
      stubs: {
        ElDialog: {
          props: ['modelValue'],
          template: '<section v-if="modelValue" class="dialog"><slot/><slot name="footer"/></section>',
        },
        ElButton: {
          props: ['disabled', 'loading'],
          template: '<button :disabled="disabled || loading"><slot/></button>',
        },
        ElInput: {
          props: ['modelValue', 'disabled'],
          emits: ['update:modelValue', 'input'],
          template: '<input :value="modelValue" :disabled="disabled" @input="$emit(\'update:modelValue\', $event.target.value); $emit(\'input\', $event.target.value)"/>',
        },
      },
    },
  })
  await flushPromises()
  await wrapper.get('.template-card button').trigger('click')
  await flushPromises()
  return wrapper
}

describe('Android Studio MCP setup', () => {
  it('displays actual diagnostics instead of claiming the server is disabled', async () => {
    const wrapper = await openSetup()

    expect(wrapper.get('.compatibility-copy').text()).toContain(failedStatus.detail)
    expect(wrapper.get('.android-diagnostics').text()).toContain('HTTP 400')
    expect(wrapper.get('.android-connection-help').text()).toContain('客户端设置')
    expect(wrapper.get('.dialog').text()).not.toContain('当前服务提供 21 个工具')
  })

  it('validates a custom HTTP path and saves the verified transport', async () => {
    const wrapper = await openSetup()
    await wrapper.get('.dialog input').setValue(endpoint)
    const verify = wrapper.findAll('.dialog button').find(button => button.text() === '验证地址')!
    await verify.trigger('click')
    await flushPromises()

    expect(api.probeAndroidStudioMcp).toHaveBeenCalledWith({ endpoint, transport: 'streamable-http' })
    const install = wrapper.findAll('.dialog button').find(button => button.text() === '配置并启用')!
    expect(install.attributes('disabled')).toBeUndefined()
    await install.trigger('click')
    await flushPromises()

    expect(api.installAndroidStudioMcp).toHaveBeenCalledWith({
      agent: 'opencode', scope: 'project', projectPath: '/app',
      endpoint, transport: 'streamable-http',
    })
  })

  it('invalidates a previous successful handshake when the address changes', async () => {
    const wrapper = await openSetup()
    await wrapper.get('.dialog input').setValue(endpoint)
    await wrapper.findAll('.dialog button').find(button => button.text() === '验证地址')!.trigger('click')
    await flushPromises()
    await wrapper.get('.dialog input').setValue('http://127.0.0.1:9999/mcp')

    const install = wrapper.findAll('.dialog button').find(button => button.text() === '配置并启用')!
    expect(install.attributes('disabled')).toBeDefined()
    expect(wrapper.get('.compatibility-copy').text()).toContain('地址或协议已变更')
    expect(api.installAndroidStudioMcp).not.toHaveBeenCalled()
  })
})
