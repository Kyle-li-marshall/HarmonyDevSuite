import type { TaskArtifact } from '../../types'


export interface ArtifactTreeDirectory {
  kind: 'directory'
  key: string
  name: string
  path: string
  children: ArtifactTreeNode[]
  fileCount: number
}

export interface ArtifactTreeFile {
  kind: 'file'
  key: string
  name: string
  path: string
  artifact: TaskArtifact
}

export type ArtifactTreeNode = ArtifactTreeDirectory | ArtifactTreeFile

export interface VisibleArtifactTreeNode {
  node: ArtifactTreeNode
  depth: number
}

function normalizedSegments(path: string): string[] {
  return path
    .replace(/\\/g, '/')
    .split('/')
    .map(segment => segment.trim())
    .filter(Boolean)
}

export function artifactTreeRelativePath(
  path: string,
  nodeId: string | null,
): string {
  const normalized = normalizedSegments(path).join('/')
  if (!nodeId) return normalized
  const nodePrefix = `nodes/${nodeId}/`
  return normalized.startsWith(nodePrefix)
    ? normalized.slice(nodePrefix.length)
    : normalized
}

function findOrCreateDirectory(
  children: ArtifactTreeNode[],
  name: string,
  path: string,
): ArtifactTreeDirectory {
  const existing = children.find(
    (child): child is ArtifactTreeDirectory => (
      child.kind === 'directory' && child.path === path
    ),
  )
  if (existing) return existing
  const directory: ArtifactTreeDirectory = {
    kind: 'directory',
    key: `directory:${path}`,
    name,
    path,
    children: [],
    fileCount: 0,
  }
  children.push(directory)
  return directory
}

function sortTree(nodes: ArtifactTreeNode[]): void {
  nodes.sort((left, right) => {
    if (left.kind !== right.kind) return left.kind === 'directory' ? -1 : 1
    return left.name.localeCompare(right.name, undefined, {
      numeric: true,
      sensitivity: 'base',
    })
  })
  for (const node of nodes) {
    if (node.kind === 'directory') sortTree(node.children)
  }
}

function updateFileCounts(nodes: ArtifactTreeNode[]): number {
  let total = 0
  for (const node of nodes) {
    if (node.kind === 'file') {
      total += 1
      continue
    }
    node.fileCount = updateFileCounts(node.children)
    total += node.fileCount
  }
  return total
}

export function buildArtifactTree(
  artifacts: TaskArtifact[],
  nodeId: string | null,
): ArtifactTreeNode[] {
  const root: ArtifactTreeNode[] = []
  const seenFiles = new Set<string>()

  for (const artifact of artifacts) {
    const relativePath = artifactTreeRelativePath(artifact.path, nodeId)
    const segments = normalizedSegments(relativePath)
    if (!segments.length) continue

    let children = root
    const directorySegments = artifact.is_directory
      ? segments
      : segments.slice(0, -1)

    for (let index = 0; index < directorySegments.length; index += 1) {
      const path = directorySegments.slice(0, index + 1).join('/')
      children = findOrCreateDirectory(
        children,
        directorySegments[index],
        path,
      ).children
    }

    if (artifact.is_directory || seenFiles.has(artifact.path)) continue
    seenFiles.add(artifact.path)
    children.push({
      kind: 'file',
      key: `file:${artifact.path}`,
      name: artifact.name || segments[segments.length - 1] || artifact.path,
      path: relativePath,
      artifact,
    })
  }

  sortTree(root)
  updateFileCounts(root)
  return root
}

export function flattenArtifactTree(
  nodes: ArtifactTreeNode[],
  expandedDirectories: ReadonlySet<string>,
  depth = 0,
): VisibleArtifactTreeNode[] {
  const visible: VisibleArtifactTreeNode[] = []
  for (const node of nodes) {
    visible.push({ node, depth })
    if (
      node.kind === 'directory'
      && expandedDirectories.has(node.path)
    ) {
      visible.push(
        ...flattenArtifactTree(node.children, expandedDirectories, depth + 1),
      )
    }
  }
  return visible
}

export function artifactAncestorDirectories(
  path: string,
  nodeId: string | null,
): string[] {
  const segments = normalizedSegments(artifactTreeRelativePath(path, nodeId))
  return segments.slice(0, -1).map(
    (_segment, index) => segments.slice(0, index + 1).join('/'),
  )
}
