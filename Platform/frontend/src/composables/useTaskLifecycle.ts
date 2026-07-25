import { computed, ref } from 'vue'
import type { Ref } from 'vue'

import { getTask } from '../api'
import type { TaskExecution } from '../types'


interface TaskLifecycleOptions {
  connected?: Ref<boolean>
  streamStatus?: Ref<string | null>
  fetchTask?: typeof getTask
  pollIntervalMs?: number
}

export function useTaskLifecycle(
  taskId: Ref<string | null>,
  options: TaskLifecycleOptions = {},
) {
  const task = ref<TaskExecution | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const fetchTask = options.fetchTask ?? getTask
  let refreshTimer: ReturnType<typeof setInterval> | null = null

  const liveStatus = computed<string>(() => {
    if (
      options.connected?.value
      && options.streamStatus?.value
    ) {
      return String(options.streamStatus.value)
    }
    return String(task.value?.status ?? 'created')
  })

  const isRunning = computed(() => liveStatus.value === 'running')
  const isCompleted = computed(() => liveStatus.value === 'completed')
  const isFailed = computed(
    () => liveStatus.value === 'failed'
      || liveStatus.value === 'interrupted',
  )
  const isCancelled = computed(() => liveStatus.value === 'cancelled')

  async function loadTask(): Promise<TaskExecution | null> {
    if (!taskId.value) return null
    loading.value = true
    error.value = null
    try {
      const response = await fetchTask(taskId.value)
      task.value = response.data
      return task.value
    } catch (reason: any) {
      error.value = reason?.message || 'Failed to load task'
      return null
    } finally {
      loading.value = false
    }
  }

  async function refreshTask(): Promise<TaskExecution | null> {
    return loadTask()
  }

  function stopPolling(): void {
    if (refreshTimer) {
      clearInterval(refreshTimer)
      refreshTimer = null
    }
  }

  function startPolling(
    afterRefresh?: () => unknown | Promise<unknown>,
  ): void {
    stopPolling()
    refreshTimer = setInterval(async () => {
      await refreshTask()
      await afterRefresh?.()
    }, options.pollIntervalMs ?? 3000)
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
    startPolling,
    stopPolling,
  }
}
