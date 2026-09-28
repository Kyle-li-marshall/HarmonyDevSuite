import { describe, expect, it } from 'vitest'
import { ref } from 'vue'

import { useDeclarativeTestReport } from '../src/composables/useDeclarativeTestReport'
import type { TaskArtifact, TaskExecution, PipelineNode } from '../src/types'
import type { TaskWorkspaceTab } from '../src/components/TaskWorkspace.vue'

const reportNode = {
  id: 'case-exec',
  type: 'agent',
  outputs: {
    test_report: {
      path: 'nodes/case-exec/outputs/autotest',
      type: 'directory',
      required: true,
    },
  },
} as PipelineNode

function task(nodes: PipelineNode[]): TaskExecution {
  return {
    id: 'task-1',
    pipeline: { nodes },
  } as TaskExecution
}

function artifact(
  path: string,
  name: string,
  modifiedAt: number,
): TaskArtifact {
  return {
    node_id: 'case-exec',
    label: 'test_report',
    path,
    name,
    size: 100,
    modified_at: modifiedAt,
    type: 'report',
    platform: 'common',
    is_text: true,
    is_directory: false,
    origin: 'current',
    is_current: true,
  }
}

function setup(
  currentArtifacts: Record<string, TaskArtifact[]>,
  loadedArtifacts: Record<string, TaskArtifact[]> = currentArtifacts,
) {
  const activeNodeId = ref<string | null>('report')
  const activeBottomTab = ref<TaskWorkspaceTab>('log')
  const selectedArtifactPath = ref<string | null>(null)
  const report = useDeclarativeTestReport({
    task: ref(task([reportNode])),
    artifactsByNode: ref(currentArtifacts),
    refreshArtifacts: async () => ({
      task_id: 'task-1',
      target_root: '',
      started_at: null,
      artifacts: loadedArtifacts,
    }),
    activeNodeId,
    activeBottomTab,
    selectedArtifactPath,
  })

  return { report, activeNodeId, activeBottomTab, selectedArtifactPath }
}

describe('useDeclarativeTestReport', () => {
  it('detects a test report output on declarative agent nodes', () => {
    const { report } = setup({})
    expect(report.hasReport.value).toBe(true)
  })

  it('opens the report HTML in the artifact browser', async () => {
    const summary = artifact(
      'nodes/case-exec/outputs/autotest/summary.json',
      'summary.json',
      30,
    )
    const olderHtml = artifact(
      'nodes/case-exec/outputs/autotest/run.html',
      'run.html',
      20,
    )
    const summaryHtml = artifact(
      'nodes/case-exec/outputs/autotest/index.html',
      'index.html',
      10,
    )
    const { report, activeNodeId, activeBottomTab, selectedArtifactPath } = setup({
      'case-exec': [summary, olderHtml, summaryHtml],
    })

    await report.openReport()
    expect(activeNodeId.value).toBe('case-exec')
    expect(activeBottomTab.value).toBe('test-report')
    expect(selectedArtifactPath.value).toBe(summaryHtml.path)
  })

  it('loads artifacts before selecting the report entry', async () => {
    const html = artifact(
      'nodes/case-exec/outputs/autotest/user-case-1/index.html',
      'index.html',
      10,
    )
    const state = setup({}, { 'case-exec': [html] })

    await state.report.openReport()
    expect(state.selectedArtifactPath.value).toBe(html.path)
    expect(state.activeNodeId.value).toBe('case-exec')
  })
})
