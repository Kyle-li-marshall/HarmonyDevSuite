import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { nextTick } from 'vue'

describe('Toast', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
    vi.resetModules()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('should export Toast with all methods', async () => {
    const { Toast } = await import('@/ui/toast')
    expect(Toast.success).toBeTypeOf('function')
    expect(Toast.error).toBeTypeOf('function')
    expect(Toast.warning).toBeTypeOf('function')
    expect(Toast.info).toBeTypeOf('function')
  })

  it('should create toast container on first call', async () => {
    const { Toast } = await import('@/ui/toast')
    Toast.info('test')
    await nextTick()
    expect(document.querySelector('.ui-toast-container')).not.toBeNull()
  })

  it('should show toast message', async () => {
    const { Toast } = await import('@/ui/toast')
    Toast.success('Operation successful')
    await nextTick()
    await nextTick()
    const container = document.querySelector('.ui-toast-container')
    expect(container?.innerHTML).toContain('Operation successful')
  })

  it('should show error toast', async () => {
    const { Toast } = await import('@/ui/toast')
    Toast.error('Error occurred')
    await nextTick()
    await nextTick()
    const container = document.querySelector('.ui-toast-container')
    expect(container?.innerHTML).toContain('Error occurred')
  })

  it('should show warning toast', async () => {
    const { Toast } = await import('@/ui/toast')
    Toast.warning('Warning message')
    await nextTick()
    await nextTick()
    const container = document.querySelector('.ui-toast-container')
    expect(container?.innerHTML).toContain('Warning message')
  })

  it('should show info toast', async () => {
    const { Toast } = await import('@/ui/toast')
    Toast.info('Info message')
    await nextTick()
    await nextTick()
    const container = document.querySelector('.ui-toast-container')
    expect(container?.innerHTML).toContain('Info message')
  })

  it('should support multiple toasts', async () => {
    const { Toast } = await import('@/ui/toast')
    Toast.info('First')
    Toast.error('Second')
    Toast.success('Third')
    await nextTick()
    await nextTick()
    const container = document.querySelector('.ui-toast-container')
    expect(container?.innerHTML).toContain('First')
    expect(container?.innerHTML).toContain('Second')
    expect(container?.innerHTML).toContain('Third')
  })
})

describe('confirm', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
    vi.resetModules()
  })

  it('should export confirm function', async () => {
    const { confirm } = await import('@/ui/toast')
    expect(confirm).toBeTypeOf('function')
  })

  it('should create confirm dialog', async () => {
    const { confirm } = await import('@/ui/toast')
    confirm('Are you sure?')
    await nextTick()
    const dialog = document.querySelector('.ui-confirm-dialog')
    expect(dialog).not.toBeNull()
    expect(dialog?.textContent).toContain('Are you sure?')
  })

  it('should show default title', async () => {
    const { confirm } = await import('@/ui/toast')
    confirm('Delete?')
    await nextTick()
    const title = document.querySelector('.ui-confirm-title')
    expect(title?.textContent).toBe('确认')
  })

  it('should show custom title', async () => {
    const { confirm } = await import('@/ui/toast')
    confirm('Delete?', 'Warning')
    await nextTick()
    const title = document.querySelector('.ui-confirm-title')
    expect(title?.textContent).toBe('Warning')
  })

  it('should resolve on confirm click', async () => {
    const { confirm } = await import('@/ui/toast')
    const promise = confirm('OK?')
    await nextTick()
    const okBtn = document.querySelector('.ui-btn-primary') as HTMLButtonElement
    okBtn?.click()
    await expect(promise).resolves.toBeUndefined()
  })

  it('should reject on cancel click', async () => {
    const { confirm } = await import('@/ui/toast')
    const promise = confirm('Cancel?')
    await nextTick()
    const cancelBtn = document.querySelectorAll('.ui-btn')[0] as HTMLButtonElement
    cancelBtn?.click()
    await expect(promise).rejects.toBe('cancel')
  })

  it('should reject on mask click', async () => {
    const { confirm } = await import('@/ui/toast')
    const promise = confirm('Mask?')
    await nextTick()
    const mask = document.querySelector('.ui-confirm-mask') as HTMLElement
    mask?.click()
    await expect(promise).rejects.toBe('cancel')
  })

  it('should render confirm and cancel buttons', async () => {
    const { confirm } = await import('@/ui/toast')
    confirm('Test')
    await nextTick()
    const actions = document.querySelector('.ui-confirm-actions')
    expect(actions?.querySelectorAll('button').length).toBe(2)
  })
})
