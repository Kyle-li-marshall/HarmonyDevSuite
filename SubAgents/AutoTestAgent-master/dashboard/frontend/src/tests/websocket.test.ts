import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'

class MockWebSocket {
  static OPEN = 1
  static CLOSED = 3
  readyState = MockWebSocket.OPEN
  onopen: (() => void) | null = null
  onclose: (() => void) | null = null
  onmessage: ((e: { data: string }) => void) | null = null
  onerror: (() => void) | null = null
  url: string
  constructor(url: string) {
    this.url = url
    MockWebSocket.instances.push(this)
  }
  close() {
    this.readyState = MockWebSocket.CLOSED
    this.onclose?.()
  }
  send = vi.fn()
  static instances: MockWebSocket[] = []
  static reset() { MockWebSocket.instances = [] }
}

describe('useWebSocket', () => {
  beforeEach(() => {
    MockWebSocket.reset()
    vi.stubGlobal('WebSocket', MockWebSocket)
    vi.useFakeTimers()
    vi.resetModules()
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('should connect on first use', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    expect(MockWebSocket.instances.length).toBeGreaterThanOrEqual(1)
    expect(ws.connected.value).toBe(false)
  })

  it('should set connected to true on ws open', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    const instance = MockWebSocket.instances[MockWebSocket.instances.length - 1]
    instance.onopen?.()
    expect(ws.connected.value).toBe(true)
  })

  it('should set connected to false on ws close', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    const instance = MockWebSocket.instances[MockWebSocket.instances.length - 1]
    instance.onopen?.()
    expect(ws.connected.value).toBe(true)
    instance.close()
    expect(ws.connected.value).toBe(false)
  })

  it('should dispatch events to listeners', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    const instance = MockWebSocket.instances[MockWebSocket.instances.length - 1]
    const callback = vi.fn()
    ws.on('task_completed', callback)
    instance.onmessage?.({ data: JSON.stringify({ event: 'task_completed', data: { task_id: 't1' } }) })
    expect(callback).toHaveBeenCalledWith({ task_id: 't1' })
  })

  it('should dispatch wildcard events', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    const instance = MockWebSocket.instances[MockWebSocket.instances.length - 1]
    const callback = vi.fn()
    ws.on('*', callback)
    const msg = { event: 'plan_completed', data: { plan_id: 'p1' } }
    instance.onmessage?.({ data: JSON.stringify(msg) })
    expect(callback).toHaveBeenCalledWith(msg)
  })

  it('should allow unsubscribing from events', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    const instance = MockWebSocket.instances[MockWebSocket.instances.length - 1]
    const callback = vi.fn()
    const unsub = ws.on('task_completed', callback)
    unsub()
    instance.onmessage?.({ data: JSON.stringify({ event: 'task_completed', data: {} }) })
    expect(callback).not.toHaveBeenCalled()
  })

  it('should ignore invalid JSON messages', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    const instance = MockWebSocket.instances[MockWebSocket.instances.length - 1]
    const callback = vi.fn()
    ws.on('test', callback)
    expect(() => instance.onmessage?.({ data: 'not json' })).not.toThrow()
    expect(callback).not.toHaveBeenCalled()
  })

  it('should schedule reconnect on close', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    useWebSocket()
    const instance = MockWebSocket.instances[MockWebSocket.instances.length - 1]
    instance.onopen?.()
    const countBefore = MockWebSocket.instances.length
    instance.close()
    vi.advanceTimersByTime(3000)
    expect(MockWebSocket.instances.length).toBeGreaterThan(countBefore)
  })

  it('should handle ws error by closing', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    const instance = MockWebSocket.instances[MockWebSocket.instances.length - 1]
    instance.onopen?.()
    const closeSpy = vi.spyOn(instance, 'close')
    instance.onerror?.()
    expect(closeSpy).toHaveBeenCalled()
  })
})

describe('useWebSocket notifications', () => {
  beforeEach(() => {
    MockWebSocket.reset()
    vi.stubGlobal('WebSocket', MockWebSocket)
    vi.resetModules()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('should add notifications', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    ws.addNotification('success', 'Task Done', 'Task completed successfully')
    expect(ws.notifications.value).toHaveLength(1)
    expect(ws.notifications.value[0].type).toBe('success')
    expect(ws.notifications.value[0].title).toBe('Task Done')
    expect(ws.notifications.value[0].read).toBe(false)
    expect(ws.unreadCount.value).toBe(1)
  })

  it('should cap notifications at 50', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    for (let i = 0; i < 55; i++) {
      ws.addNotification('info', `N${i}`, `Body ${i}`)
    }
    expect(ws.notifications.value.length).toBeLessThanOrEqual(50)
  })

  it('should mark all as read', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    ws.addNotification('info', 'A', 'a')
    ws.addNotification('error', 'B', 'b')
    expect(ws.unreadCount.value).toBe(2)
    ws.markAllRead()
    expect(ws.unreadCount.value).toBe(0)
    expect(ws.notifications.value.every(n => n.read)).toBe(true)
  })

  it('should clear all notifications', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    ws.addNotification('info', 'A', 'a')
    ws.addNotification('info', 'B', 'b')
    ws.clearNotifications()
    expect(ws.notifications.value).toHaveLength(0)
    expect(ws.unreadCount.value).toBe(0)
  })

  it('notification items should have unique ids', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    ws.addNotification('info', 'A', 'a')
    ws.addNotification('info', 'B', 'b')
    const ids = ws.notifications.value.map(n => n.id)
    expect(new Set(ids).size).toBe(2)
  })

  it('notification should have ISO timestamp', async () => {
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    ws.addNotification('success', 'T', 'b')
    const time = ws.notifications.value[0].time
    expect(() => new Date(time)).not.toThrow()
  })
})

describe('useWebSocket browser notify', () => {
  beforeEach(() => {
    MockWebSocket.reset()
    vi.stubGlobal('WebSocket', MockWebSocket)
    vi.resetModules()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('should call Notification when permission granted', async () => {
    const MockNotification = vi.fn() as any
    MockNotification.permission = 'granted'
    vi.stubGlobal('Notification', MockNotification)
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    ws.notify('Task Done', 'Details')
    expect(MockNotification).toHaveBeenCalledWith('Task Done', { body: 'Details', icon: '/favicon.ico' })
  })

  it('should request permission when not decided', async () => {
    const requestPermission = vi.fn().mockResolvedValue('granted')
    const MockNotification = vi.fn() as any
    MockNotification.permission = 'default'
    MockNotification.requestPermission = requestPermission
    vi.stubGlobal('Notification', MockNotification)
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    ws.notify('Title')
    expect(requestPermission).toHaveBeenCalled()
  })

  it('should not notify when permission denied', async () => {
    const MockNotification = vi.fn() as any
    MockNotification.permission = 'denied'
    vi.stubGlobal('Notification', MockNotification)
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    ws.notify('Title')
    expect(MockNotification).not.toHaveBeenCalled()
  })

  it('should handle missing Notification API', async () => {
    const origNotification = (globalThis as any).Notification
    delete (globalThis as any).Notification
    const { useWebSocket } = await import('@/composables/useWebSocket')
    const ws = useWebSocket()
    expect(() => ws.notify('Title')).not.toThrow()
    if (origNotification !== undefined) {
      ;(globalThis as any).Notification = origNotification
    }
  })
})
