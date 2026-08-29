import { ref, watch, onUnmounted, computed } from 'vue'
import type { Ref } from 'vue'

import type { NodeTrace } from '../types'
import { getNodeTrace } from '../api'

const POLL_INTERVAL_MS = 3000

export function useNodeTrace(
  taskId: Ref<string | null | undefined>,
  nodeId: Ref<string | null | undefined>,
  nodeStatus: Ref<string | null | undefined>,
) {
  const trace = ref<NodeTrace | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  let currentLoadId = 0
  let pollTimer: ReturnType<typeof setInterval> | null = null

  const isLive = computed(() =>
    nodeStatus.value === 'in_progress' ||
    nodeStatus.value === 'running' ||
    nodeStatus.value === 'ready' ||
    nodeStatus.value === 'pending',
  )

  async function loadTrace() {
    if (!taskId.value || !nodeId.value) {
      trace.value = null
      return
    }
    const loadId = ++currentLoadId
    // Only show loading spinner on first load, not on polls
    if (!trace.value) loading.value = true
    error.value = null
    try {
      const res = await getNodeTrace(taskId.value, nodeId.value)
      if (loadId === currentLoadId) {
        trace.value = res.data
      }
    } catch (e: any) {
      if (loadId === currentLoadId) {
        error.value = e?.response?.data?.detail || e?.message || 'Failed to load trace'
        // Keep stale data on poll failure instead of clearing
        if (!trace.value) trace.value = null
      }
    } finally {
      if (loadId === currentLoadId) {
        loading.value = false
      }
    }
  }

  function startPolling() {
    if (pollTimer) return
    pollTimer = setInterval(() => {
      if (isLive.value) loadTrace()
    }, POLL_INTERVAL_MS)
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  // Load on node/task change
  watch(
    [taskId, nodeId],
    () => {
      stopPolling()
      trace.value = null
      loadTrace().then(() => {
        if (isLive.value) startPolling()
      })
    },
    { immediate: true },
  )

  // Start/stop polling based on node status
  watch(isLive, (live) => {
    if (live) {
      // Clear stale data and load fresh trace immediately when node
      // becomes live (e.g. after resuming from failed)
      trace.value = null
      loadTrace()
      startPolling()
    } else {
      stopPolling()
      // Final load to get the complete trace
      loadTrace()
    }
  })

  onUnmounted(stopPolling)

  return {
    trace,
    loading,
    error,
    isLive,
    reload: loadTrace,
  }
}
