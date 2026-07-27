import type { PipelineNode } from '../../types'


const incrementalKmpNodeIds = [
  'scope-bind',
  'diff-analyze',
  'incremental-migrate',
  'validate',
  'test-design',
  'test-execution',
  'report',
]

const legacyIncrementalDependencies: Readonly<Record<string, string[]>> = {
  'scope-bind': [],
  'diff-analyze': ['scope-bind'],
  'incremental-migrate': ['diff-analyze'],
  'validate': ['incremental-migrate'],
  'test-design': ['diff-analyze'],
  'test-execution': ['validate', 'test-design'],
  'report': ['test-execution'],
}

export function isLegacyIncrementalGraph(nodes: PipelineNode[]): boolean {
  if (nodes.some(node => node.type === 'agent' || node.type === 'command')) {
    return false
  }
  const nodeIds = new Set(nodes.map(node => node.id))
  const hasIncrementalNodes = incrementalKmpNodeIds.every(id => nodeIds.has(id))
  const hasPersistedTopology = nodes.some(node =>
    Boolean(node.loop_back_to) || Boolean(node.depends_on?.length),
  )
  return hasIncrementalNodes && !hasPersistedTopology
}

export function displayDependencies(
  node: PipelineNode,
  legacyIncremental: boolean,
): string[] {
  return legacyIncremental
    ? legacyIncrementalDependencies[node.id] || []
    : node.depends_on || []
}

export function displayLoopBackTarget(
  node: PipelineNode,
  legacyIncremental: boolean,
): string | null {
  if (node.loop_back_to) return node.loop_back_to
  if (
    legacyIncremental
    && (node.id === 'validate' || node.id === 'report')
  ) {
    return 'incremental-migrate'
  }
  return null
}
