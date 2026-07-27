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

  async function refreshOutputs(): Promise<TaskArtifactsResponse | null> {
    if (!task.value || loading.value) return null
    loading.value = true
    error.value = null
    try {
      const response = await fetchArtifacts(task.value.id)
      artifactsByNode.value = response.data.artifacts ?? {}
      return response.data
    } catch (reason: any) {
      error.value = reason?.message || 'Failed to load node outputs'
      return null
    } finally {
      loading.value = false
    }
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
