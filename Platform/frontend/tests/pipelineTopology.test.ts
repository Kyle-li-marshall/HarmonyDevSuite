import { describe, expect, it } from 'vitest'

import {
  displayDependencies,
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
    remediation: null,
    depends_on: [],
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

    const typedNodes = ids.map(id => node(id, { type: 'agent' }))
    expect(isLegacyIncrementalGraph(typedNodes)).toBe(false)
  })

  it('detects remediation edges as persisted topology', () => {
    const migrate = node('migrate', { type: 'agent' })
    const validate = node('validate', {
      type: 'agent',
      depends_on: ['migrate'],
      remediation: {
        back_to: 'migrate',
        max_rounds: 3,
        decision: {
          output: 'result',
          json_pointer: '/verdict',
          outcomes: { succeeded: ['P'], remediate: ['R'], blocked: ['B'], failed: ['F'] },
        },
      },
    })
    expect(isLegacyIncrementalGraph([migrate, validate])).toBe(false)
    expect(displayDependencies(validate, false)).toEqual(['migrate'])
  })
})
