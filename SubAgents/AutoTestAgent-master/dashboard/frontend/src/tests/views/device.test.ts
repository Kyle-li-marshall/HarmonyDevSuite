import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createWebHistory } from 'vue-router'
import DeviceView from '@/views/DeviceView.vue'

const mockListDevices = vi.fn()
const mockSelectDevice = vi.fn()

vi.mock('@/api', () => ({
  listDevices: (...args: any[]) => mockListDevices(...args),
  selectDevice: (...args: any[]) => mockSelectDevice(...args),
}))

vi.mock('@/ui', async () => {
  const actual = await vi.importActual('@/ui') as any
  return {
    ...actual,
    Toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
  }
})

function createTestRouter() {
  return createRouter({
    history: createWebHistory(),
    routes: [
      { path: '/devices', name: 'devices', component: DeviceView },
    ],
  })
}

describe('DeviceView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('should render page title', async () => {
    mockListDevices.mockResolvedValue({ devices: [], hdc_available: true })
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.page-title').text()).toBe('设备管理')
  })

  it('should show loading state initially', async () => {
    mockListDevices.mockImplementation(() => new Promise(() => {}))
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.loading-state').exists()).toBe(true)
  })

  it('should show empty state when no devices', async () => {
    mockListDevices.mockResolvedValue({ devices: [], hdc_available: true })
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.empty-state').exists()).toBe(true)
    expect(wrapper.find('.empty-title').text()).toBe('未检测到设备')
  })

  it('should show HDC available status', async () => {
    mockListDevices.mockResolvedValue({ devices: [], hdc_available: true })
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.hdc-ok').exists()).toBe(true)
    expect(wrapper.text()).toContain('可用')
  })

  it('should show HDC unavailable status', async () => {
    mockListDevices.mockResolvedValue({ devices: [], hdc_available: false, hdc_detail: 'hdc not found' })
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.hdc-warn').exists()).toBe(true)
    expect(wrapper.text()).toContain('不可用')
  })

  it('should render device cards', async () => {
    mockListDevices.mockResolvedValue({
      devices: [
        { device_sn: 'SN001', ip: '192.168.1.1', port: 8710, is_current: true, status: 'online', model: 'Mate 60', detail: '' },
        { device_sn: 'SN002', ip: '192.168.1.2', port: 8710, is_current: false, status: 'offline', model: 'P60', detail: '' },
      ],
      hdc_available: true,
    })
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.findAll('.device-card')).toHaveLength(2)
    expect(wrapper.text()).toContain('SN001')
    expect(wrapper.text()).toContain('SN002')
  })

  it('should mark current device', async () => {
    mockListDevices.mockResolvedValue({
      devices: [
        { device_sn: 'SN001', ip: '192.168.1.1', port: 8710, is_current: true, status: 'online', model: 'Mate 60', detail: '' },
      ],
      hdc_available: true,
    })
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.is-current').exists()).toBe(true)
    expect(wrapper.find('.dc-current-label').text()).toBe('当前设备')
  })

  it('should show switch button for non-current online devices', async () => {
    mockListDevices.mockResolvedValue({
      devices: [
        { device_sn: 'SN002', ip: '192.168.1.2', port: 8710, is_current: false, status: 'online', model: 'P60', detail: '' },
      ],
      hdc_available: true,
    })
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('切换到此设备')
  })

  it('should show unavailable for offline non-current devices', async () => {
    mockListDevices.mockResolvedValue({
      devices: [
        { device_sn: 'SN003', ip: '192.168.1.3', port: 8710, is_current: false, status: 'offline', model: '', detail: '' },
      ],
      hdc_available: true,
    })
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('不可用')
  })

  it('should show device count', async () => {
    mockListDevices.mockResolvedValue({
      devices: [
        { device_sn: 'SN001', ip: '192.168.1.1', port: 8710, is_current: true, status: 'online', model: '', detail: '' },
      ],
      hdc_available: true,
    })
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('.count-tag').text()).toBe('1 devices')
  })

  it('should handle API error gracefully', async () => {
    mockListDevices.mockRejectedValue(new Error('Network error'))
    const router = createTestRouter()
    router.push('/devices')
    await router.isReady()
    const wrapper = mount(DeviceView, { global: { plugins: [router] } })
    await flushPromises()
    const { Toast } = await import('@/ui')
    expect(Toast.error).toHaveBeenCalled()
  })
})
