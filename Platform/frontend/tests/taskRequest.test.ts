import { describe, expect, it } from 'vitest'

import {
  assertTaskAgentSelection,
  buildStaticPromptPreview,
  reportLanguageForLocale,
  withReportLanguage,
} from '../src/features/tasks/taskRequest'
import type { Scenario } from '../src/types'


const scenario = {
  id: 'static',
  pipeline: {
    nodes: [
      {
        id: 'analyze',
        name: 'Analyze',
        prompt: 'Write ${outputs.result}',
        skill: 'analysis',
        agent: { skill: 'analysis' },
      },
    ],
  },
} as Scenario

describe('static task request behavior', () => {
  it('rejects a response that changes the selected execution agent', () => {
    expect(() => assertTaskAgentSelection(
      'deveco-coder',
      { coding_agent_type: 'opencode' },
    )).toThrow('选择了 deveco-coder，后端返回 opencode')

    expect(() => assertTaskAgentSelection(
      'deveco-coder',
      { coding_agent_type: 'deveco-coder' },
    )).not.toThrow()
  })

  it('locks report language from the active locale', () => {
    expect(reportLanguageForLocale('en-US')).toBe('en')
    expect(reportLanguageForLocale('zh-CN')).toBe('zh')
    expect(
      withReportLanguage({
        scenario_id: 'static',
        android_project_path: '/source',
        target_project_path: '/target',
        coding_agent_type: 'deveco-coder',
      }, 'en').report_language,
    ).toBe('en')
  })

  it('previews committed YAML prompts without a dynamic API', () => {
    const preview = buildStaticPromptPreview(
      scenario,
      'opencode',
      [
        {
          agent_type: 'opencode',
          installed: true,
          ready: true,
          version: '1',
          path: '/bin/opencode',
          error: null,
        },
      ],
    )

    expect(preview.items).toEqual([
      {
        node_id: 'analyze',
        node_name: 'Analyze',
        skill: 'analysis',
        subagent_type: null,
        prompt: 'Write ${outputs.result}',
      },
    ])
    expect(preview.agentAvailable).toBe(true)
    expect(preview.agentPath).toBe('/bin/opencode')
  })
})
