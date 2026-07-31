import { describe, expect, it } from 'vitest'

import {
  artifactAncestorDirectories,
  artifactTreeRelativePath,
  buildArtifactTree,
  flattenArtifactTree,
} from '../src/features/tasks/artifactTree'
import type { TaskArtifact } from '../src/types'


function artifact(path: string, name: string): TaskArtifact {
  return {
    node_id: 'ui-migrate',
    label: name,
    path,
    name,
    size: 42,
    modified_at: 1,
    type: 'data',
    platform: 'common',
    is_text: true,
    is_directory: false,
    origin: 'current',
    is_current: true,
  }
}

describe('artifact directory tree', () => {
  const artifacts = [
    artifact(
      'nodes/ui-migrate/gates/execution.json',
      'execution.json',
    ),
    artifact(
      'nodes/ui-migrate/outputs/evidence/snapshots/page_0001/meta.json',
      'meta.json',
    ),
    artifact(
      'nodes/ui-migrate/outputs/evidence/snapshots/page_0001/view.xml',
      'view.xml',
    ),
  ]

  it('removes the active-node prefix and groups files by directory', () => {
    const tree = buildArtifactTree(artifacts, 'ui-migrate')

    expect(tree.map(node => node.name)).toEqual(['gates', 'outputs'])
    expect(tree[1]).toMatchObject({
      kind: 'directory',
      name: 'outputs',
      fileCount: 2,
    })
  })

  it('only flattens children of expanded directories', () => {
    const tree = buildArtifactTree(artifacts, 'ui-migrate')

    expect(flattenArtifactTree(tree, new Set()).map(row => row.node.name))
      .toEqual(['gates', 'outputs'])
    expect(
      flattenArtifactTree(
        tree,
        new Set(['outputs', 'outputs/evidence']),
      ).map(row => row.node.name),
    ).toEqual(['gates', 'outputs', 'evidence', 'snapshots'])
  })

  it('returns every ancestor needed to reveal a selected file', () => {
    const path = artifacts[1].path

    expect(artifactTreeRelativePath(path, 'ui-migrate')).toBe(
      'outputs/evidence/snapshots/page_0001/meta.json',
    )
    expect(artifactAncestorDirectories(path, 'ui-migrate')).toEqual([
      'outputs',
      'outputs/evidence',
      'outputs/evidence/snapshots',
      'outputs/evidence/snapshots/page_0001',
    ])
  })
})
