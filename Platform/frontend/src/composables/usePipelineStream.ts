import { ref, onMounted, onUnmounted, watch, from 'vue'
import type { WsMessage } from '../types'

export function usePipelineStream(taskIdRef: Ref<string | null>) {
  const ws = ref<WebSocket | null>(null)
  const messages = ref<WsMessage[]>([])
  const connected = ref(false)
  const stdoutLines = ref<Record<string, string[]>>({})
  const nodeStatuses = ref<Record<string, string>>({})
  const loopRounds = ref<Record<string, { round: number; max_rounds: number }>>({})

  const baseUrl = computed(() => {
    if (!taskIdRef.value) return null
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
    return `${protocol}//${location.host}/ws/tasks/${taskIdRef.value}`
  })

  function connect() {
    if (!taskIdRef.value) return
    const url = baseUrl.value
    if (!url) return
    const socket = new WebSocket(url)
    socket.onopen = () => { connected.value = true }
    socket.onclose = () => { connected.value = false }
    socket.onerror = () => { connected.value = false }
    socket.onmessage = (event) => {
      const msg: WsMessage = JSON.parse(event.data)
      messages.value.push(msg)
      if (msg.type === 'node_status_changed' && msg.node_id && msg.status) {
        nodeStatuses.value[msg.node_id] = msg.status
      }
      if (msg.type === 'stdout_line' && msg.node_id && msg.line) {
        if (!stdoutLines.value[msg.node_id]) stdoutLines.value[msg.node_id] = []
        stdoutLines.value[msg.node_id].push(msg.line)
      }
      if (msg.type === 'loop_round_changed' && msg.node_id) {
        loopRounds.value[msg.node_id] = { round: msg.round || 1, max_rounds: msg.max_rounds || 2 }
      }
    }
    ws.value = socket
  }

  function disconnect() {
    if (ws.value) {
      ws.value.close()
      ws.value = null
    }
    connected.value = false
  }

  watch(taskIdRef, (newId, oldId) => {
    if (oldId) disconnect()
    if (newId) connect()
  })

  onMounted(() => { if (taskIdRef.value) connect() })
  onUnmounted(() => disconnect())

  return { messages, connected, stdoutLines, nodeStatuses, loopRounds, connect, disconnect }
}