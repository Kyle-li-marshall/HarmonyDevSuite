import { computed, ref } from 'vue'
import type { Ref } from 'vue'

import { getTaskArtifacts } from '../api'
import type {
  TaskArtifact,
  TaskArtifactsResponse,
  TaskExecution,
} from '../types'


interface NodeOutputOptions {
  fetchArtifacts?: typeof getTaskArtifacts
}

export function useNodeOutputs(
  task: Ref<TaskExecution | null>,
  activeNodeId: Ref<string | null>,
  options: NodeOutputOptions = {},
) {
  const artifactsByNode = ref<Record<string, TaskArtifact[]>>({})
  const loading = ref(false)
  const error = ref<string | null>(null)
  const selectedArtifactPath = ref<string | null>(null)
  const fetchArtifacts = options.fetchArtifacts ?? getTaskArtifacts
  let refreshPromise: Promise<TaskArtifactsResponse | null> | null = null

  const activeArtifacts = computed(() => {
    if (!activeNodeId.value) return []
    return artifactsByNode.value[activeNodeId.value] ?? []
  })

  const selectedArtifact = computed(() => {
    if (!selectedArtifactPath.value) return null
    return activeArtifacts.value.find(
      artifact => artifact.path === selectedArtifactPath.value,
    ) ?? null
  })

  function startRefresh(): Promise<TaskArtifactsResponse | null> {
    loading.value = true
    error.value = null
    refreshPromise = (async () => {
      try {
        const response = await fetchArtifacts(task.value!.id)
        artifactsByNode.value = response.data.artifacts ?? {}
        return response.data
      } catch (reason: any) {
        error.value = reason?.message || 'Failed to load node outputs'
        return null
      } finally {
        loading.value = false
        refreshPromise = null
      }
    })()
    return refreshPromise
  }

  function refreshOutputs(): Promise<TaskArtifactsResponse | null> {
    if (!task.value) return Promise.resolve(null)
    return refreshPromise ?? startRefresh()
  }

  function selectArtifact(artifact: TaskArtifact | null): void {
    selectedArtifactPath.value = artifact?.path ?? null
  }

  return {
    artifactsByNode,
    loading,
    error,
    selectedArtifactPath,
    activeArtifacts,
    selectedArtifact,
    refreshOutputs,
    selectArtifact,
  }
}
