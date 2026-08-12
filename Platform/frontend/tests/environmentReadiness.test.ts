import { describe, expect, it } from 'vitest'

import { buildEnvironmentReadiness, countOnlineDevices } from '../src/features/environment/environmentReadiness'
import { createEnvironmentConfigForm } from '../src/features/environment/environmentConfigModel'
import type { AgentStatus, McpInstance } from '../src/types'

const readyAgent: AgentStatus = {
  agent_type: 'opencode',
  installed: true,
  ready: true,
  version: '1.0.0',
  path: '/bin/opencode',
  error: null,
}

const readyMcp = (templateId: string): McpInstance => ({
  id: `mcp-${templateId}`,
  templateId,
  name: templateId,
  description: '',
  transport: 'stdio',
  command: 'command',
  args: [],
  url: '',
  env: {},
  enabled: true,
  scope: 'global',
  healthStatus: 'ready',
  healthDetail: 'ready',
})

describe('environment readiness', () => {
  it('recognizes the online status returned by the HDC device API', () => {
    expect(countOnlineDevices([
      { status: 'online' },
      { status: 'connected' },
      { status: 'offline' },
    ])).toBe(2)
  })

  it('covers migration and D2C capabilities without requiring optional validation services for code generation', () => {
    const config = createEnvironmentConfigForm()
    config.platform.tools.deveco_path = '/Applications/DevEco-Studio.app'
    config.platform.figma!.token_configured = true
    const skills = new Set([
      'hmos-batch-ui-align',
      'hmos-incremental-ui-align',
      'hmos-spec-generate',
      'hmos-test-case-generation',
      'hmos-convert-pipeline',
      'android-project-analyst-team',
      'android-to-kmp-migrator-team',
      'kmp-test-validator-team',
      'figma-fetch-react',
      'react-preview-setup',
      'react-to-arkui',
      'ui-reconstruction-score',
      'workflow-generalist',
    ])

    const result = buildEnvironmentReadiness({
      config,
      agents: [readyAgent],
      skillNames: skills,
      homegraphReady: true,
      mcpInstances: [readyMcp('homegraph')],
      androidStudioMcpRunning: false,
      hdcAvailable: true,
      connectedDevices: 0,
    })

    expect(result.scenarios.map(item => item.id)).toEqual([
      'arkts',
      'kmp',
      'd2c-arkui',
      'd2c-compose',
    ])
    expect(result.scenarios.find(item => item.id === 'arkts')?.primaryState).toBe('ready')
    expect(result.scenarios.find(item => item.id === 'd2c-arkui')?.primaryState).toBe('ready')
    expect(result.scenarios.find(item => item.id === 'd2c-compose')?.primaryState).toBe('ready')
    expect(result.scenarios.find(item => item.id === 'kmp')?.completeState).toBe('warning')
  })

  it('reports blocking basics separately from full-validation recommendations', () => {
    const result = buildEnvironmentReadiness({
      config: createEnvironmentConfigForm(),
      agents: [],
      skillNames: new Set(),
      homegraphReady: false,
      mcpInstances: [],
      androidStudioMcpRunning: false,
      hdcAvailable: false,
      connectedDevices: 0,
    })

    const arkts = result.scenarios.find(item => item.id === 'arkts')!
    const compose = result.scenarios.find(item => item.id === 'd2c-compose')!
    expect(arkts.primaryState).toBe('missing')
    expect(arkts.primaryMissing).toBeGreaterThan(0)
    expect(arkts.completeMissing).toBeGreaterThan(arkts.primaryMissing)
    expect(compose.checks.find(item => item.id === 'figma-token')?.state).toBe('missing')
    expect(compose.primaryMissing).toBeGreaterThan(0)
  })
})
