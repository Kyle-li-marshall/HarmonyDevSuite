import { ref, computed, onUnmounted } from 'vue'
import type { WsMessage } from '@/types'

const wsRef = ref<WebSocket | null>(null)
const connected = ref(false)
const listeners = new Map<string, Set<(data: any) => void>>()
let reconnectTimer: ReturnType<typeof setTimeout> | null = null
let initialized = false

interface WsNotification {
  id: number
  type: string
  title: string
  body?: string
  read: boolean
  timestamp: number
  time: string
}

const notifications = ref<WsNotification[]>([])
let nextNotificationId = 0

const MAX_NOTIFICATIONS = 50

function addNotification(type: string, title: string, body?: string) {
  notifications.value.push({
    id: nextNotificationId++,
    type,
    title,
    body,
    read: false,
    timestamp: Date.now(),
    time: new Date().toISOString(),
  })
  if (notifications.value.length > MAX_NOTIFICATIONS) {
    notifications.value = notifications.value.slice(-MAX_NOTIFICATIONS)
  }
}

function markAllRead() {
  notifications.value.forEach(n => n.read = true)
}

function clearNotifications() {
  notifications.value = []
}

const unreadCount = computed(() => notifications.value.filter(n => !n.read).length)

function getWsUrl(): string {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${location.host}/ws`
}

function connect() {
  if (wsRef.value?.readyState === WebSocket.OPEN) return
  try {
    const ws = new WebSocket(getWsUrl())
    wsRef.value = ws

    ws.onopen = () => {
      connected.value = true
      if (reconnectTimer) {
        clearTimeout(reconnectTimer)
        reconnectTimer = null
      }
    }

    ws.onmessage = (e) => {
      try {
        const msg: WsMessage = JSON.parse(e.data)
        const cbs = listeners.get(msg.event)
        if (cbs) cbs.forEach(cb => cb(msg.data))
        const allCbs = listeners.get('*')
        if (allCbs) allCbs.forEach(cb => cb(msg))
      } catch {}
    }

    ws.onclose = () => {
      connected.value = false
      wsRef.value = null
      scheduleReconnect()
    }

    ws.onerror = () => {
      ws.close()
    }
  } catch {
    scheduleReconnect()
  }
}

function scheduleReconnect() {
  if (reconnectTimer) return
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null
    connect()
  }, 3000)
}

function disconnect() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
  if (wsRef.value) {
    wsRef.value.onclose = null
    wsRef.value.onerror = null
    wsRef.value.onmessage = null
    wsRef.value.onopen = null
    wsRef.value.close()
    wsRef.value = null
  }
  connected.value = false
}

export function useWebSocket() {
  if (!initialized) {
    initialized = true
    connect()
  }

  function on(event: string, callback: (data: any) => void) {
    if (!listeners.has(event)) listeners.set(event, new Set())
    listeners.get(event)!.add(callback)
    const unsubscribe = () => { listeners.get(event)?.delete(callback) }
    onUnmounted(unsubscribe)
    return unsubscribe
  }

  function notify(title: string, body?: string) {
    if (!('Notification' in window)) return
    if (Notification.permission === 'granted') {
      new Notification(title, { body, icon: '/favicon.ico' })
    } else if (Notification.permission !== 'denied') {
      Notification.requestPermission().then(p => {
        if (p === 'granted') new Notification(title, { body, icon: '/favicon.ico' })
      })
    }
  }

  return { connected, on, notify, disconnect, notifications, addNotification, markAllRead, clearNotifications, unreadCount }
}
