import { describe, expect, it } from 'vitest'

import { presentAgentLogLine } from '../src/features/tasks/agentLogPresentation'


describe('presentAgentLogLine', () => {
  it('shows assistant text without the protocol envelope', () => {
    expect(presentAgentLogLine(JSON.stringify({
      type: 'text',
      part: { type: 'text', text: 'Starting environment checks.' },
      sessionID: 'hidden',
    }))).toBe('Starting environment checks.')
  })

  it('summarizes tool activity without command input or output', () => {
    const raw = JSON.stringify({
      type: 'tool_use',
      part: {
        type: 'tool',
        tool: 'bash',
        state: {
          status: 'completed',
          title: 'Check DevEco environment',
          input: { command: 'cat ~/.hometrans/config.json' },
          output: 'secret diagnostic output',
        },
      },
    })

    expect(presentAgentLogLine(raw)).toBe(
      '✓ bash · Check DevEco environment',
    )
    expect(presentAgentLogLine(raw)).not.toContain('command')
    expect(presentAgentLogLine(raw)).not.toContain('secret')
  })

  it('hides step protocol noise and preserves plain logs', () => {
    expect(presentAgentLogLine('{"type":"step_start","part":{}}')).toBeNull()
    expect(presentAgentLogLine('Gradle build completed')).toBe(
      'Gradle build completed',
    )
  })
})
