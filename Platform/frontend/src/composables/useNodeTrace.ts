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

  // isLive includes pending/ready so the watch triggers an initial
  // load when a node transitions from cancelled→pending (cancel+resume).
  // But shouldPoll only starts continuous polling for truly active states,
  // avoiding wasteful requests on pending nodes waiting on upstream deps.
  const isLive = computed(() =>
    nodeStatus.value === 'in_progress' ||
    nodeStatus.value === 'running' ||
    nodeStatus.value === 'ready' ||
    nodeStatus.value === 'pending',
  )

  const shouldPoll = computed(() =>
    nodeStatus.value === 'in_progress' ||
    nodeStatus.value === 'running',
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
      if (shouldPoll.value) loadTrace()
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
        if (shouldPoll.value) startPolling()
      })
    },
    { immediate: true },
  )

  // Clear stale data and reload when the node becomes live (e.g. after
  // resuming from failed) or reaches a terminal state (final snapshot).
  watch(isLive, (live) => {
    if (live) {
      // Clear stale data and load fresh trace immediately when node
      // becomes live (e.g. after resuming from failed)
      trace.value = null
      loadTrace()
    } else {
      stopPolling()
      // Final load to get the complete trace
      loadTrace()
    }
  })

  // Start/stop continuous polling independently of isLive so that
  // pending/ready -> running transitions begin polling even though
  // isLive stayed true throughout.
  watch(shouldPoll, (polling) => {
    if (polling) {
      startPolling()
    } else {
      stopPolling()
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
