import { computed } from 'vue'
import type { Ref } from 'vue'

import {
  findTestReportArtifact,
  hasDeclaredTestReport,
} from '../features/tasks/testReportPresentation'
import type {
  TaskArtifact,
  TaskArtifactsResponse,
  TaskExecution,
} from '../types'
import type { TaskWorkspaceTab } from '../components/TaskWorkspace.vue'

interface DeclarativeTestReportOptions {
  task: Ref<TaskExecution | null>
  artifactsByNode: Ref<Record<string, TaskArtifact[]>>
  refreshArtifacts: () => Promise<TaskArtifactsResponse | null>
  activeNodeId: Ref<string | null>
  activeBottomTab: Ref<TaskWorkspaceTab>
  selectedArtifactPath: Ref<string | null>
}

export function useDeclarativeTestReport(
  options: DeclarativeTestReportOptions,
) {
  const hasReport = computed(() => hasDeclaredTestReport(
    options.task.value?.pipeline.nodes ?? [],
  ))

  async function openReport(): Promise<boolean> {
    let artifact = findTestReportArtifact(options.artifactsByNode.value)
    if (!artifact) {
      const response = await options.refreshArtifacts()
      artifact = findTestReportArtifact(
        response?.artifacts ?? options.artifactsByNode.value,
      )
    }
    if (!artifact) return false

    options.activeNodeId.value = artifact.node_id
    options.selectedArtifactPath.value = artifact.path
    options.activeBottomTab.value = 'test-report'
    return true
  }

  return { hasReport, openReport }
}
