import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createWebHistory } from 'vue-router'
import ConfigView from '@/views/ConfigView.vue'

const mockGetConfig = vi.fn()
const mockGetLocalConfig = vi.fn()
const mockUpdateLocalConfig = vi.fn()

vi.mock('@/api', () => ({
  getConfig: (...args: any[]) => mockGetConfig(...args),
  getLocalConfig: (...args: any[]) => mockGetLocalConfig(...args),
  updateLocalConfig: (...args: any[]) => mockUpdateLocalConfig(...args),
}))

vi.mock('@/ui', async () => {
  const actual = await vi.importActual('@/ui') as any
  return {
    ...actual,
    Toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
  }
})

const defaultConfig = {
  decision_model: {
    name: 'qwen3.5-plus',
    base_url: 'https://api.example.com',
    api_key: 'sk-test',
    api_version: 'v1',
    temperature: 0.1,
    top_p: 0.9,
    frequency_penalty: 0.5,
    max_token: 8192,
  },
  execute_model: {
    name: 'gui-plus',
    base_url: 'https://api.example.com',
    api_key: 'sk-test',
    api_version: 'v1',
    provider: 'openai',
  },
  device: {
    device_sn: null,
    ip: '127.0.0.1',
    port: 8710,
  },
  agent: {
    max_steps: 50,
    lang: 'zh',
    verbose: true,
    task_timeout: 1800,
  },
}

function createTestRouter() {
  return createRouter({
    history: createWebHistory(),
    routes: [{ path: '/config', name: 'config', component: ConfigView }],
  })
}

describe('ConfigView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('should render page title', async () => {
    mockGetConfig.mockResolvedValue(defaultConfig)
    mockGetLocalConfig.mockResolvedValue({})
    const router = createTestRouter()
    router.push('/config')
    await router.isReady()
    const wrapper = mount(ConfigView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.page-title').text()).toBe('系统配置')
  })

  it('should show config hint', async () => {
    mockGetConfig.mockResolvedValue(defaultConfig)
    mockGetLocalConfig.mockResolvedValue({})
    const router = createTestRouter()
    router.push('/config')
    await router.isReady()
    const wrapper = mount(ConfigView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('config.local.yaml')
  })

  it('should render model configuration section', async () => {
    mockGetConfig.mockResolvedValue(defaultConfig)
    mockGetLocalConfig.mockResolvedValue({})
    const router = createTestRouter()
    router.push('/config')
    await router.isReady()
    const wrapper = mount(ConfigView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('决策模型')
    expect(wrapper.text()).toContain('执行模型')
    expect(wrapper.text()).toContain('模型名称')
    expect(wrapper.text()).toContain('API 地址')
    expect(wrapper.text()).toContain('API Key')
    expect(wrapper.text()).toContain('提供商')
  })

  it('should render device configuration section', async () => {
    mockGetConfig.mockResolvedValue(defaultConfig)
    mockGetLocalConfig.mockResolvedValue({})
    const router = createTestRouter()
    router.push('/config')
    await router.isReady()
    const wrapper = mount(ConfigView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('设备')
    expect(wrapper.text()).toContain('设备序列号')
    expect(wrapper.text()).toContain('IP 地址')
  })

  it('should render agent configuration section', async () => {
    mockGetConfig.mockResolvedValue(defaultConfig)
    mockGetLocalConfig.mockResolvedValue({})
    const router = createTestRouter()
    router.push('/config')
    await router.isReady()
    const wrapper = mount(ConfigView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('Agent')
  })

  it('should render save and reset buttons', async () => {
    mockGetConfig.mockResolvedValue(defaultConfig)
    mockGetLocalConfig.mockResolvedValue({})
    const router = createTestRouter()
    router.push('/config')
    await router.isReady()
    const wrapper = mount(ConfigView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('保存配置')
    expect(wrapper.text()).toContain('重置')
  })

  it('should render temperature slider', async () => {
    mockGetConfig.mockResolvedValue(defaultConfig)
    mockGetLocalConfig.mockResolvedValue({})
    const router = createTestRouter()
    router.push('/config')
    await router.isReady()
    const wrapper = mount(ConfigView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('Temperature')
  })

  it('should render Top P slider', async () => {
    mockGetConfig.mockResolvedValue(defaultConfig)
    mockGetLocalConfig.mockResolvedValue({})
    const router = createTestRouter()
    router.push('/config')
    await router.isReady()
    const wrapper = mount(ConfigView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('Top P')
  })

  it('should render Frequency Penalty slider', async () => {
    mockGetConfig.mockResolvedValue(defaultConfig)
    mockGetLocalConfig.mockResolvedValue({})
    const router = createTestRouter()
    router.push('/config')
    await router.isReady()
    const wrapper = mount(ConfigView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('Frequency Penalty')
  })

  it('should handle API error on load', async () => {
    mockGetConfig.mockRejectedValue(new Error('Failed'))
    mockGetLocalConfig.mockResolvedValue({})
    const router = createTestRouter()
    router.push('/config')
    await router.isReady()
    const wrapper = mount(ConfigView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.page-title').exists()).toBe(true)
  })
})
