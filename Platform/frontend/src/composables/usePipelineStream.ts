import { ref, shallowRef, computed, onMounted, onUnmounted, watch } from 'vue'
import type { Ref } from 'vue'
import type { WsMessage, ProcessInfo, TestExecutionProgress } from '../types'


export interface RemediationStateInfo {
  controller_node_id: string
  back_to_node_id: string
  round: number
  max_rounds: number
  verdict: string | null
  status: string
  outcome: string | null
  feedback_path: string | null
}

export interface PipelineStreamOptions {
  createWebSocket?: (url: string) => WebSocket
  reconnectDelayMs?: number
}

export function usePipelineStream(
  taskIdRef: Ref<string | null>,
  options: PipelineStreamOptions = {},
) {
  const ws = shallowRef<WebSocket | null>(null)
  const messages = ref<WsMessage[]>([])
  const connected = ref(false)
  const stdoutLines = ref<Record<string, string[]>>({})
  const nodeStatuses = ref<Record<string, string>>({})
  const nodeDurations = ref<Record<string, number | null>>({})
  const remediationStates = ref<Record<string, RemediationStateInfo>>({})
  const taskStatus = ref<string | null>(null)
  const processes = ref<ProcessInfo[]>([])
  const directExecutionReady = ref(false)
  const directExecutionNodes = ref<{ id: string; name: string }[]>([])
  const testExecutionProgress = ref<TestExecutionProgress | null>(null)
  const testExecutionCompleted = ref(false)
  const testExecutionLines = ref<string[]>([])
  const createWebSocket = options.createWebSocket
    ?? ((url: string) => new WebSocket(url))
  const reconnectDelayMs = options.reconnectDelayMs ?? 1000
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null
  let allowReconnect = false

  const baseUrl = computed(() => {
    if (!taskIdRef.value) return null
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
    return `${protocol}//${location.host}/ws/tasks/${taskIdRef.value}`
  })

  function clearReconnectTimer(): void {
    if (reconnectTimer) {
      clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
  }

  function scheduleReconnect(): void {
    if (!allowReconnect || !taskIdRef.value || reconnectTimer) return
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null
      connect()
    }, reconnectDelayMs)
  }

  function connect() {
    if (!taskIdRef.value) return
    allowReconnect = true
    clearReconnectTimer()
    if (
      ws.value
      && (
        ws.value.readyState === WebSocket.CONNECTING
        || ws.value.readyState === WebSocket.OPEN
      )
    ) {
      return
    }
    const url = baseUrl.value
    if (!url) return
    const socket = createWebSocket(url)
    socket.onopen = () => {
      if (ws.value === socket) connected.value = true
    }
    socket.onclose = () => {
      if (ws.value !== socket) return
      ws.value = null
      connected.value = false
      scheduleReconnect()
    }
    socket.onerror = () => {
      if (ws.value !== socket) return
      connected.value = false
      scheduleReconnect()
    }
    socket.onmessage = (event) => {
      if (ws.value !== socket) return
      const msg: WsMessage = JSON.parse(event.data)
      if (msg.type === 'heartbeat') return
      messages.value.push(msg)
      if (msg.type === 'init' && msg.status) {
        taskStatus.value = msg.status
        remediationStates.value = {}
        if (msg.nodes) {
          for (const n of msg.nodes) {
            nodeStatuses.value[n.id] = n.status
          }
        }
        if (msg.remediation_states) {
          for (const [controllerId, state] of Object.entries(msg.remediation_states)) {
            remediationStates.value[controllerId] = state as RemediationStateInfo
          }
        }
        if (msg.processes && msg.processes.length > 0) {
          processes.value = msg.processes
        }
      }
      if (msg.type === 'task_started' && msg.task_id) {
        taskStatus.value = 'running'
      }
      if (msg.type === 'task_completed' && msg.status) {
        taskStatus.value = msg.status
        processes.value = []
      }
      if (msg.type === 'task_failed') {
        taskStatus.value = 'failed'
        processes.value = []
        for (const id of Object.keys(nodeStatuses.value)) {
          if (nodeStatuses.value[id] === 'in_progress') {
            nodeStatuses.value[id] = 'failed'
          }
        }
      }
      if (msg.type === 'node_status_changed' && msg.node_id && msg.status) {
        nodeStatuses.value[msg.node_id] = msg.status
        if (msg.duration_seconds != null) {
          nodeDurations.value[msg.node_id] = msg.duration_seconds
        }
      }
      if (msg.type === 'stdout_line' && msg.node_id && msg.line) {
        if (!stdoutLines.value[msg.node_id]) stdoutLines.value[msg.node_id] = []
        stdoutLines.value[msg.node_id].push(msg.line)
      }
      if (msg.type === 'remediation_state_changed' && msg.controller_node_id) {
        remediationStates.value[msg.controller_node_id] = {
          controller_node_id: msg.controller_node_id,
          back_to_node_id: msg.back_to_node_id ?? '',
          round: msg.round ?? 1,
          max_rounds: msg.max_rounds ?? 1,
          verdict: msg.verdict ?? null,
          status: msg.status ?? 'running',
          outcome: msg.outcome ?? null,
          feedback_path: msg.feedback_path ?? null,
        }
      }
      if (msg.type === 'task_cancelled') {
        taskStatus.value = 'cancelled'
        processes.value = []
        for (const id of Object.keys(nodeStatuses.value)) {
          if (nodeStatuses.value[id] === 'in_progress' || nodeStatuses.value[id] === 'pending') {
            nodeStatuses.value[id] = 'cancelled'
          }
        }
      }
      if (msg.type === 'process_update' && msg.pid) {
        const status = (msg.status as ProcessInfo['status']) || 'running'
        if (status === 'terminated' || status === 'killed') {
          processes.value = processes.value.filter(p => p.pid !== msg.pid)
        } else {
          const procInfo: ProcessInfo = {
            pid: msg.pid,
            task_id: msg.task_id,
            agent_type: msg.agent_type || 'unknown',
            status,
            started_at: msg.started_at || new Date().toISOString(),
          }
          const idx = processes.value.findIndex(p => p.pid === procInfo.pid)
          if (idx >= 0) {
            processes.value.splice(idx, 1, procInfo)
          } else {
            processes.value = [...processes.value, procInfo]
          }
        }
      }
      if (msg.type === 'direct_execution_ready' && msg.direct_nodes) {
        directExecutionReady.value = true
        directExecutionNodes.value = msg.direct_nodes
      }
      if (msg.type === 'test_execution_progress' && msg.progress) {
        testExecutionProgress.value = msg.progress as TestExecutionProgress
        if (msg.line) {
          testExecutionLines.value.push(msg.line)
        }
      }
      if (msg.type === 'test_execution_completed') {
        testExecutionCompleted.value = true
      }
    }
    ws.value = socket
  }

  function disconnect() {
    allowReconnect = false
    clearReconnectTimer()
    const socket = ws.value
    ws.value = null
    if (socket) {
      socket.close()
    }
    connected.value = false
  }

  watch(taskIdRef, (newId, oldId) => {
    if (oldId) disconnect()
    if (newId) connect()
  })

  onMounted(() => { if (taskIdRef.value) connect() })
  onUnmounted(() => disconnect())

  return { messages, connected, stdoutLines, nodeStatuses, nodeDurations, remediationStates, taskStatus, processes, directExecutionReady, directExecutionNodes, testExecutionProgress, testExecutionCompleted, testExecutionLines, connect, disconnect }
}
