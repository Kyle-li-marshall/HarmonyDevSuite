import type { PipelineNode, TaskArtifact } from '../../types'

export function hasDeclaredTestReport(
  nodes: readonly PipelineNode[],
): boolean {
  return nodes.some(node => !!node.outputs?.test_report)
}

export function findTestReportArtifact(
  artifactsByNode: Record<string, TaskArtifact[]>,
): TaskArtifact | null {
  const candidates = Object.values(artifactsByNode)
    .flat()
    .filter(artifact => artifact.label === 'test_report' && !artifact.is_directory)
  if (!candidates.length) return null

  const htmlReports = candidates.filter(
    artifact => /\.html?$/i.test(artifact.name),
  )
  const reportPool = htmlReports.length ? htmlReports : candidates
  const indexReport = reportPool.find(
    artifact => artifact.name.toLowerCase() === 'index.html',
  )
  if (indexReport) return indexReport

  return [...reportPool].sort((a, b) => (
    b.modified_at - a.modified_at || b.path.localeCompare(a.path)
  ))[0] ?? null
}
