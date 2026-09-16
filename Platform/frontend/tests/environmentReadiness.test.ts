import { describe, expect, it } from 'vitest'

import {
  buildEnvironmentReadiness,
  countOnlineDevices,
  environmentScenarioIdFor,
} from '../src/features/environment/environmentReadiness'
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
  it('maps concrete migration scenarios to the shared environment model', () => {
    expect(environmentScenarioIdFor('incremental-android-to-arkts')).toBe('arkts')
    expect(environmentScenarioIdFor('incremental-android-to-kmp')).toBe('kmp')
    expect(environmentScenarioIdFor('d2c-figma-to-arkui')).toBe('d2c-arkui')
    expect(environmentScenarioIdFor('d2c-figma-to-composeui')).toBe('d2c-compose')
    expect(environmentScenarioIdFor('cppcrash-analysis')).toBeNull()
  })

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
    const arktsChecks = result.scenarios.find(item => item.id === 'arkts')!.checks
    expect(arktsChecks.some(item => item.id === 'deveco-mcp')).toBe(false)
    expect(arktsChecks.some(item => item.id === 'homegraph-mcp')).toBe(false)
    expect(arktsChecks.some(item => item.id === 'homegraph')).toBe(true)
    expect(result.scenarios.find(item => item.id === 'd2c-arkui')?.primaryState).toBe('ready')
    expect(result.scenarios.find(item => item.id === 'd2c-compose')?.primaryState).toBe('ready')
    const arkuiD2cChecks = result.scenarios.find(item => item.id === 'd2c-arkui')!.checks
    expect(arkuiD2cChecks.some(item => item.id === 'deveco-mcp')).toBe(false)
    expect(arkuiD2cChecks.some(item => item.id === 'vision-model')).toBe(true)
    const composeD2cChecks = result.scenarios.find(item => item.id === 'd2c-compose')!.checks
    expect(composeD2cChecks.some(item => item.id === 'android-studio-mcp')).toBe(false)
    expect(composeD2cChecks.some(item => item.id === 'deveco-mcp')).toBe(false)
    expect(composeD2cChecks.some(item => item.id === 'vision-model')).toBe(true)
    const kmp = result.scenarios.find(item => item.id === 'kmp')!
    expect(kmp.completeState).toBe('warning')
    expect(kmp.checks.some(item => item.id === 'homegraph-mcp')).toBe(false)
    expect(kmp.checks.some(item => item.id === 'homegraph')).toBe(true)
    expect(kmp.primaryCheckIds).toContain('homegraph')
  })

  it('checks the selected agent and concrete scenario skills', () => {
    const config = createEnvironmentConfigForm()
    config.platform.tools.deveco_path = '/Applications/DevEco-Studio.app'
    const result = buildEnvironmentReadiness({
      config,
      agents: [readyAgent],
      skillNames: new Set(['incremental-skill']),
      homegraphReady: true,
      mcpInstances: [],
      androidStudioMcpRunning: false,
      hdcAvailable: false,
      connectedDevices: 0,
      selectedAgentType: 'deveco-coder',
      requiredSkillNames: ['incremental-skill'],
    })
    const arkts = result.scenarios.find(item => item.id === 'arkts')!

    expect(arkts.checks.find(item => item.id === 'coding-agent')?.state).toBe('missing')
    expect(arkts.checks.find(item => item.id.startsWith('skills-'))?.state).toBe('ready')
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

  it('keeps visual alignment and E2E model readiness independent', () => {
    const config = createEnvironmentConfigForm()
    Object.assign(config.autotest.unified_model, {
      name: 'e2e-model',
      base_url: 'https://example.test/v1',
      api_key_configured: true,
    })
    Object.assign(config.autotest.verify_model, {
      name: 'verify-model',
      base_url: 'https://verify.example/v1',
      api_key_configured: true,
    })

    const result = buildEnvironmentReadiness({
      config,
      agents: [],
      skillNames: new Set(),
      homegraphReady: false,
      mcpInstances: [],
      androidStudioMcpRunning: false,
      hdcAvailable: false,
      connectedDevices: 0,
    })
    const checks = result.scenarios.find(item => item.id === 'arkts')!.checks

    expect(checks.filter(item => item.id === 'e2e-models')).toHaveLength(1)
    expect(checks.find(item => item.id === 'e2e-models')?.state).toBe('ready')
    expect(checks.find(item => item.id === 'vision-model')?.state).toBe('missing')
    expect(checks.some(item => item.id === 'autotest-models')).toBe(false)

    Object.assign(config.platform.ui_visual_alignment!.multimodal_model, {
      name: 'vision-model',
      base_url: 'https://vision.example/v1',
      api_key_configured: true,
    })
    const configured = buildEnvironmentReadiness({
      config,
      agents: [],
      skillNames: new Set(),
      homegraphReady: false,
      mcpInstances: [],
      androidStudioMcpRunning: false,
      hdcAvailable: false,
      connectedDevices: 0,
    })
    const configuredChecks = configured.scenarios
      .find(item => item.id === 'arkts')!.checks
    expect(configuredChecks.find(item => item.id === 'vision-model')?.state).toBe('ready')
    expect(configuredChecks.find(item => item.id === 'e2e-models')?.state).toBe('ready')

    config.platform.ui_visual_alignment!.multimodal_model.enabled = false
    const disabled = buildEnvironmentReadiness({
      config,
      agents: [],
      skillNames: new Set(),
      homegraphReady: false,
      mcpInstances: [],
      androidStudioMcpRunning: false,
      hdcAvailable: false,
      connectedDevices: 0,
    })
    const disabledChecks = disabled.scenarios
      .find(item => item.id === 'arkts')!.checks
    expect(disabledChecks.find(item => item.id === 'vision-model')?.state).toBe('missing')
    expect(disabledChecks.find(item => item.id === 'e2e-models')?.state).toBe('ready')
  })

  it('requires unified, decision, execution, and verify models in layered mode', () => {
    const config = createEnvironmentConfigForm()
    config.autotest.agent_mode = 'layered'
    for (const model of [
      config.autotest.unified_model,
      config.autotest.decision_model,
      config.autotest.execute_model,
      config.autotest.verify_model,
    ]) {
      Object.assign(model, {
        name: 'configured-model',
        base_url: 'https://example.test/v1',
        api_key_configured: true,
      })
    }

    const result = buildEnvironmentReadiness({
      config,
      agents: [],
      skillNames: new Set(),
      homegraphReady: false,
      mcpInstances: [],
      androidStudioMcpRunning: false,
      hdcAvailable: false,
      connectedDevices: 0,
    })
    const e2eCheck = result.scenarios
      .find(item => item.id === 'arkts')!
      .checks.find(item => item.id === 'e2e-models')

    expect(e2eCheck?.state).toBe('ready')
  })
})
