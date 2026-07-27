import { mount } from '@vue/test-utils'
import { defineComponent, h, ref } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { usePipelineStream } from '../src/composables/usePipelineStream'


class FakeWebSocket {
  static instances: FakeWebSocket[] = []

  readonly url: string
  readyState = WebSocket.CONNECTING
  onopen: WebSocket['onopen'] = null
  onclose: WebSocket['onclose'] = null
  onerror: WebSocket['onerror'] = null
  onmessage: WebSocket['onmessage'] = null

  constructor(url: string) {
    this.url = url
    FakeWebSocket.instances.push(this)
  }

  open(): void {
    this.readyState = WebSocket.OPEN
    this.onopen?.(new Event('open'))
  }

  serverClose(): void {
    this.readyState = WebSocket.CLOSED
    this.onclose?.(new CloseEvent('close'))
  }

  sendMessage(message: Record<string, unknown>): void {
    this.onmessage?.(new MessageEvent('message', {
      data: JSON.stringify(message),
    }))
  }

  close(): void {
    this.readyState = WebSocket.CLOSED
    this.onclose?.(new CloseEvent('close'))
  }
}

afterEach(() => {
  vi.useRealTimers()
  FakeWebSocket.instances = []
})

describe('usePipelineStream', () => {
  it('recovers after disconnect and stops reconnecting after disposal', async () => {
    vi.useFakeTimers()
    const taskId = ref<string | null>('task-1')
    let stream!: ReturnType<typeof usePipelineStream>
    const host = defineComponent({
      setup() {
        stream = usePipelineStream(taskId, {
          createWebSocket: url => new FakeWebSocket(url) as unknown as WebSocket,
          reconnectDelayMs: 50,
        })
        return () => h('div')
      },
    })
    const wrapper = mount(host)

    expect(FakeWebSocket.instances).toHaveLength(1)
    FakeWebSocket.instances[0].open()
    expect(stream.connected.value).toBe(true)

    FakeWebSocket.instances[0].serverClose()
    expect(stream.connected.value).toBe(false)
    await vi.advanceTimersByTimeAsync(50)
    expect(FakeWebSocket.instances).toHaveLength(2)

    FakeWebSocket.instances[1].open()
    FakeWebSocket.instances[1].sendMessage({
      type: 'init',
      status: 'running',
      nodes: [{ id: 'build', status: 'in_progress' }],
    })
    FakeWebSocket.instances[1].sendMessage({ type: 'task_cancelled' })
    expect(stream.taskStatus.value).toBe('cancelled')
    expect(stream.nodeStatuses.value.build).toBe('cancelled')

    wrapper.unmount()
    await vi.advanceTimersByTimeAsync(100)
    expect(FakeWebSocket.instances).toHaveLength(2)
  })

  it('ignores messages from a stale socket after task replacement', async () => {
    const taskId = ref<string | null>('task-1')
    let stream!: ReturnType<typeof usePipelineStream>
    const host = defineComponent({
      setup() {
        stream = usePipelineStream(taskId, {
          createWebSocket: url => new FakeWebSocket(url) as unknown as WebSocket,
        })
        return () => h('div')
      },
    })
    const wrapper = mount(host)
    const stale = FakeWebSocket.instances[0]

    taskId.value = 'task-2'
    await wrapper.vm.$nextTick()
    expect(FakeWebSocket.instances).toHaveLength(2)
    stale.sendMessage({ type: 'task_failed' })
    expect(stream.taskStatus.value).not.toBe('failed')

    wrapper.unmount()
  })
})
