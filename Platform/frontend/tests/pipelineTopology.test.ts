import { describe, expect, it } from 'vitest'

import {
  displayDependencies,
  displayLoopBackTarget,
  isLegacyIncrementalGraph,
} from '../src/features/tasks/pipelineTopology'
import type { PipelineNode } from '../src/types'


function node(
  id: string,
  overrides: Partial<PipelineNode> = {},
): PipelineNode {
  return {
    id,
    name: id,
    description: '',
    inputs: {},
    outputs: {},
    gates: {},
    is_loop: false,
    max_rounds: 1,
    sub_nodes: [],
    depends_on: [],
    loop_back_to: null,
    loop_label: null,
    status: 'pending',
    started_at: null,
    ended_at: null,
    duration_seconds: null,
    ...overrides,
  }
}

describe('pipeline display topology', () => {
  it('renders a declarative DAG exactly from production node dependencies', () => {
    const analyze = node('analyze', { type: 'agent' })
    const build = node('build', {
      type: 'command',
      depends_on: ['analyze'],
    })
    const nodes = [analyze, build]

    expect(isLegacyIncrementalGraph(nodes)).toBe(false)
    expect(displayDependencies(build, false)).toEqual(['analyze'])
    expect(displayLoopBackTarget(build, false)).toBeNull()
  })

  it('isolates the old incremental display fallback from typed workflows', () => {
    const ids = [
      'scope-bind',
      'diff-analyze',
      'incremental-migrate',
      'validate',
      'test-design',
      'test-execution',
      'report',
    ]
    const legacyNodes = ids.map(id => node(id))
    expect(isLegacyIncrementalGraph(legacyNodes)).toBe(true)
    expect(displayDependencies(node('test-execution'), true)).toEqual([
      'validate',
      'test-design',
    ])
    expect(displayLoopBackTarget(node('validate'), true)).toBe(
      'incremental-migrate',
    )

    const typedNodes = ids.map(id => node(id, { type: 'agent' }))
    expect(isLegacyIncrementalGraph(typedNodes)).toBe(false)
  })
})
