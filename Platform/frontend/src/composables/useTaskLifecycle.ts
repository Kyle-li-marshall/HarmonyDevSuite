import { ref, computed } from 'vue'
import type { Ref } from 'vue'
import type { TaskExecution } from '../types'

/**
 * Manages task lifecycle state: loading, refreshing, and status.
 * Extracted from PipelineRunView to reduce its surface area.
 */
export function useTaskLifecycle(taskIdRef: Ref<string | null>) {
  const task = ref<TaskExecution | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  const liveStatus = computed<string>(() => {
    if (task.value?.status) return String(task.value.status)
    return 'created'
  })

  const isRunning = computed(() => liveStatus.value === 'running')
  const isCompleted = computed(() => liveStatus.value === 'completed')
  const isFailed = computed(() => liveStatus.value === 'failed' || liveStatus.value === 'interrupted')
  const isCancelled = computed(() => liveStatus.value === 'cancelled')

  async function loadTask() {
    if (!taskIdRef.value) return
    loading.value = true
    error.value = null
    try {
      const { getTask } = await import('../api')
      const result = await getTask(taskIdRef.value)
      task.value = result.data ?? result as any
    } catch (e: any) {
      error.value = e?.message || 'Failed to load task'
    } finally {
      loading.value = false
    }
  }

  async function refreshTask() {
    await loadTask()
  }

  return {
    task,
    loading,
    error,
    liveStatus,
    isRunning,
    isCompleted,
    isFailed,
    isCancelled,
    loadTask,
    refreshTask,
  }
}
