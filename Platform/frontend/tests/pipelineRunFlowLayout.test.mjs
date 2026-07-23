import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

test('renders the pipeline execution flow inline without floating controls', async () => {
  const source = await readFile(new URL('../src/views/PipelineRunView.vue', import.meta.url), 'utf8')

  assert.match(source, /class="execution-flow-panel/)
  assert.match(source, /class="execution-flow-body/)
  assert.match(source, /<PipelineFlow\s+fullscreen/)
  assert.match(source, /@node-click="selectNode"/)
  assert.ok(source.includes(':nodes="task.pipeline.nodes"'), 'keeps the pipeline nodes binding')
  assert.ok(source.includes(':node-statuses="nodeStatuses"'), 'keeps the node statuses binding')
  assert.ok(source.includes(':node-durations="nodeDurations"'), 'keeps the node durations binding')
  assert.ok(source.includes(':loop-rounds="loopRounds"'), 'keeps the loop rounds binding')
  assert.ok(source.includes(':migrate-validate-rounds="migrateValidateRounds"'), 'keeps the migration validation rounds binding')
  assert.ok(source.includes(':active-node-id="activeNodeId"'), 'keeps the active node binding')

  const disconnectWarningIndex = source.indexOf('disconnect-warn-bar')
  const executionFlowPanelIndex = source.indexOf('execution-flow-panel')
  const processMonitorIndex = source.indexOf('<!-- Process Monitor Strip -->')
  const executionFlowPanelEnd = source.indexOf('</section>', executionFlowPanelIndex)
  const executionFlowPanel = source.slice(executionFlowPanelIndex, executionFlowPanelEnd)

  assert.ok(disconnectWarningIndex >= 0, 'includes the disconnect warning marker')
  assert.ok(executionFlowPanelIndex >= 0, 'includes the inline execution flow marker')
  assert.ok(processMonitorIndex >= 0, 'includes the process monitor marker')
  assert.ok(disconnectWarningIndex < executionFlowPanelIndex, 'places the execution flow after the disconnect warning')
  assert.ok(executionFlowPanelIndex < processMonitorIndex, 'places the execution flow before the process monitor')
  assert.ok(executionFlowPanel.includes("t('pipelineRun.flowTitle')"), 'includes the flow title inside the inline execution panel')
  assert.match(source, /\.pipeline-workspace\s*\{\s*min-height:\s*0;/, 'allows the workspace to shrink beneath the inline flow')

  assert.doesNotMatch(source, /flowPanelOpen/)
  assert.doesNotMatch(source, /flow-floating-panel/)
  assert.doesNotMatch(source, /mini-node-chip/)
})

test('renders view actions directly in the task header without a dropdown', async () => {
  const source = await readFile(new URL('../src/views/PipelineRunView.vue', import.meta.url), 'utf8')

  assert.doesNotMatch(source, /viewDropdownOpen/)
  assert.doesNotMatch(source, /view-dropdown-wrapper/)
  assert.doesNotMatch(source, /view-dropdown-menu/)
  assert.doesNotMatch(source, /view-dropdown-item/)
  assert.ok(source.includes('showChecklistDialog = true'))
  assert.ok(source.includes('showIntentsDialog = true'))
  assert.ok(source.includes('showReportDialog = true'))

  const headerStart = source.indexOf('<header')
  const headerEnd = source.indexOf('</header>', headerStart)
  assert.ok(headerStart >= 0 && headerEnd > headerStart, 'task header should exist')
  const headerSource = source.slice(headerStart, headerEnd)

  assert.ok(headerSource.includes('class="header-view-actions flex items-center gap-2 flex-shrink-0"'))
  assert.ok(headerSource.includes('@click="showChecklistDialog = true"'))
  assert.ok(headerSource.includes('@click="showIntentsDialog = true"'))
  assert.ok(headerSource.includes('@click="showReportDialog = true"'))

  const refreshIndex = headerSource.indexOf('@click="refreshTask"')
  const checklistIndex = headerSource.indexOf('@click="showChecklistDialog = true"')
  const intentsIndex = headerSource.indexOf('@click="showIntentsDialog = true"')
  const reportIndex = headerSource.indexOf('@click="showReportDialog = true"')
  const executionIndex = headerSource.indexOf('@click="showExecutionDialog = true"')

  for (const [label, index] of [
    ['refresh', refreshIndex],
    ['checklist', checklistIndex],
    ['test cases', intentsIndex],
    ['report', reportIndex],
    ['execution', executionIndex],
  ]) {
    assert.ok(index >= 0, `${label} action should exist in the task header`)
  }

  assert.ok(refreshIndex < checklistIndex)
  assert.ok(checklistIndex < intentsIndex)
  assert.ok(intentsIndex < reportIndex)
  assert.ok(reportIndex < executionIndex)
  assert.ok(source.includes('class="header-right flex items-center gap-2 min-w-0 overflow-x-auto"'))
})

test('renders migrate-validation rounds on the loop edge instead of its nodes', async () => {
  const flowSource = await readFile(new URL('../src/components/PipelineFlow.vue', import.meta.url), 'utf8')
  const nodeSource = await readFile(new URL('../src/components/PipelineFlowNode.vue', import.meta.url), 'utf8')

  assert.ok(flowSource.includes("n.id === 'validate'"))
  assert.ok(flowSource.includes('getNodeRound(n.id) || getNodeRound(loopBackTo)'))
  assert.ok(flowSource.includes('round: 0'), 'shows 0/max before the migrate-validation loop starts')
  assert.ok(flowSource.includes('migrateValidateRound.round}/${migrateValidateRound.max_rounds}'))
  assert.ok(flowSource.includes("getNodeRound('test-execution') || { round: 0, max_rounds: 3 }"))
  assert.ok(nodeSource.includes("!['incremental-migrate', 'validate'].includes(data.pipelineNode.id)"))
})

test('uses a display-only loop topology for legacy incremental KMP tasks', async () => {
  const source = await readFile(new URL('../src/components/PipelineFlow.vue', import.meta.url), 'utf8')

  assert.ok(source.includes('isLegacyIncrementalGraph(props.nodes)'))
  assert.ok(source.includes("'validate': ['incremental-migrate']"))
  assert.ok(source.includes("'test-design': ['diff-analyze']"))
  assert.ok(source.includes("'test-execution': ['validate', 'test-design']"))
  assert.ok(source.includes("node.id === 'validate' || node.id === 'report'"))
  assert.ok(source.includes('const branchY = -230'))
  assert.ok(source.includes("sourceHandle: 'top'"))
  assert.ok(source.includes("targetHandle: 'bottom'"))
})
