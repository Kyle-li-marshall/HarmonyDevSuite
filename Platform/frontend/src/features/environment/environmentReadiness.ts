import type { AgentStatus, EnvironmentConfig, McpInstance } from '../../types'

export type ReadinessState = 'ready' | 'warning' | 'missing'

export interface ReadinessCheck {
  id: string
  label: string
  detail: string
  state: ReadinessState
  action?: 'agent' | 'homegraph' | 'mcp' | 'tools' | 'vision' | 'autotest' | 'figma' | 'devices'
}

export interface ScenarioReadiness {
  id: string
  icon: string
  name: string
  description: string
  primaryLabel: string
  primaryState: ReadinessState
  primaryMissing: number
  completeLabel: string
  completeState: ReadinessState
  completeMissing: number
  primaryCheckIds: string[]
  checks: ReadinessCheck[]
}

export interface EnvironmentReadinessInput {
  config: EnvironmentConfig
  agents: AgentStatus[]
  skillNames: Set<string>
  homegraphReady: boolean
  mcpInstances: McpInstance[]
  androidStudioMcpRunning: boolean
  hdcAvailable: boolean
  connectedDevices: number
  selectedAgentType?: string
  requiredSkillNames?: string[]
}

export type EnvironmentScenarioId = 'arkts' | 'kmp' | 'd2c-arkui' | 'd2c-compose'

export function environmentScenarioIdFor(scenarioId: string | undefined): EnvironmentScenarioId | null {
  if (!scenarioId) return null
  if (scenarioId === 'd2c-figma-to-arkui') return 'd2c-arkui'
  if (scenarioId === 'd2c-figma-to-composeui') return 'd2c-compose'
  if (scenarioId.includes('android-to-arkts')) return 'arkts'
  if (scenarioId.includes('android-to-kmp') || scenarioId.startsWith('kmp-')) return 'kmp'
  return null
}

export function countOnlineDevices(devices: Array<{ status?: string }>): number {
  return devices.filter(device => ['online', 'connected'].includes(String(device.status || '').toLowerCase())).length
}

const ARKTS_SKILLS = [
  'hmos-batch-ui-align',
  'hmos-incremental-ui-align',
  'hmos-spec-generate',
  'hmos-test-case-generation',
  'hmos-convert-pipeline',
]

const KMP_SKILLS = [
  'android-project-analyst-team',
  'android-to-kmp-migrator-team',
  'kmp-test-validator-team',
]

const D2C_ARKUI_SKILLS = [
  'figma-fetch-react',
  'react-preview-setup',
  'react-to-arkui',
  'ui-reconstruction-score',
]

const D2C_COMPOSE_SKILLS = ['workflow-generalist']

function configuredModel(
  model: { enabled?: boolean; name?: string; base_url?: string; api_key_configured?: boolean } | undefined,
) {
  return Boolean(model?.enabled !== false && model?.name?.trim() && model?.base_url?.trim() && model.api_key_configured)
}

function check(
  id: string,
  label: string,
  ready: boolean,
  readyDetail: string,
  missingDetail: string,
  action?: ReadinessCheck['action'],
  missingState: ReadinessState = 'missing',
): ReadinessCheck {
  return {
    id,
    label,
    detail: ready ? readyDetail : missingDetail,
    state: ready ? 'ready' : missingState,
    action: ready ? undefined : action,
  }
}

function skillsCheck(skillNames: Set<string>, required: string[]): ReadinessCheck {
  const missing = required.filter(name => !skillNames.has(name))
  return check(
    `skills-${required.join('-')}`,
    '场景 Skills',
    missing.length === 0,
    `${required.length} 个必需 Skill 已加载`,
    `缺少 ${missing.join('、')}`,
    'agent',
  )
}

function scenario(
  base: Omit<ScenarioReadiness, 'primaryState' | 'primaryMissing' | 'completeState' | 'completeMissing' | 'primaryCheckIds' | 'checks'>,
  primaryChecks: ReadinessCheck[],
  completeOnlyChecks: ReadinessCheck[],
): ScenarioReadiness {
  const primaryMissing = primaryChecks.filter(item => item.state === 'missing').length
  const completeChecks = [...primaryChecks, ...completeOnlyChecks]
  const completeMissing = completeChecks.filter(item => item.state !== 'ready').length
  return {
    ...base,
    primaryState: primaryMissing === 0 ? 'ready' : 'missing',
    primaryMissing,
    completeState: completeMissing === 0 ? 'ready' : 'warning',
    completeMissing,
    primaryCheckIds: primaryChecks.map(item => item.id),
    checks: completeChecks,
  }
}

export function buildEnvironmentReadiness(input: EnvironmentReadinessInput) {
  const readyAgents = input.agents.filter(agent => agent.ready)
  const selectedReadyAgents = input.selectedAgentType
    ? readyAgents.filter(agent => agent.agent_type === input.selectedAgentType)
    : readyAgents
  const agentCheck = check(
    'coding-agent',
    'Coding Agent',
    selectedReadyAgents.length > 0,
    selectedReadyAgents.map(agent => agent.agent_type === 'deveco-coder' ? 'DevEco Code' : agent.agent_type).join('、'),
    input.selectedAgentType
      ? `当前选择的 ${input.selectedAgentType} 尚未就绪`
      : '未发现可用的 Coding Agent',
    'agent',
  )
  const homegraphCheck = check(
    'homegraph',
    'HomeGraph',
    input.homegraphReady,
    '代码图谱工具可用',
    '需要安装或升级 HomeGraph',
    'homegraph',
  )
  const devecoReady = Boolean(input.config.platform.tools.deveco_path?.trim())
  const devecoCheck = check(
    'deveco',
    'DevEco Studio',
    devecoReady,
    input.config.platform.tools.deveco_path || '已配置',
    '未配置 DevEco Studio 路径',
    'tools',
  )
  const hdcCheck = check(
    'hdc',
    'HDC',
    input.hdcAvailable,
    'HDC 命令可用',
    '未找到可用的 HDC',
    'tools',
  )
  const deviceCheck = check(
    'harmony-device',
    'HarmonyOS 设备',
    input.connectedDevices > 0,
    `已连接 ${input.connectedDevices} 台设备`,
    '未检测到在线设备；连接真机或启动模拟器后重新检测',
    'devices',
    'warning',
  )
  const visualModel = input.config.platform.ui_visual_alignment?.multimodal_model
  const visionCheck = check(
    'vision-model',
    'UI视觉对齐模型',
    configuredModel(visualModel),
    visualModel?.name || '已配置',
    '完整视觉验收必须配置独立视觉模型',
    'vision',
  )
  const reviewModelReady = [
    input.config.autotest.unified_model,
    input.config.autotest.decision_model,
    input.config.autotest.execute_model,
  ].some(configuredModel)
  const e2eModelReady = input.config.autotest.agent_mode === 'layered'
    ? [
        input.config.autotest.unified_model,
        input.config.autotest.decision_model,
        input.config.autotest.execute_model,
        input.config.autotest.verify_model,
      ].every(configuredModel)
    : [input.config.autotest.unified_model, input.config.autotest.verify_model].every(configuredModel)
  const e2eModelCheck = check(
    'e2e-models',
    'E2E配置模型',
    e2eModelReady,
    input.config.autotest.agent_mode === 'layered'
      ? '统一、规划、执行和验证模型均已配置'
      : '统一和验证模型已配置',
    input.config.autotest.agent_mode === 'layered'
      ? '分层模式需要配置统一、规划、执行和验证模型'
      : '单模型模式需要配置统一和验证模型',
    'autotest',
    'warning',
  )
  const figmaCheck = check(
    'figma-token',
    'Figma Token',
    Boolean(input.config.platform.figma?.token_configured),
    '访问令牌已安全配置',
    '使用 Figma 链接拉取设计稿时需要配置',
    'figma',
  )
  const readyMcpInstances = input.mcpInstances.filter(
    item => item.enabled && (item.healthStatus === 'ready' || item.healthStatus === 'configured'),
  )
  const homegraphMcpCheck = check(
    'homegraph-mcp',
    'HomeGraph MCP',
    readyMcpInstances.some(item => item.templateId === 'homegraph'),
    '已为 Agent 注册',
    'CLI 可用，但尚未为 Agent 注册 MCP',
    'mcp',
    'warning',
  )
  const devecoMcpCheck = check(
    'deveco-mcp',
    'DevEco MCP',
    readyMcpInstances.some(item => item.templateId === 'deveco-cli'),
    'ArkTS 诊断与构建能力已连接',
    '建议为 Agent 配置 DevEco MCP',
    'mcp',
    'warning',
  )
  const androidStudioMcpCheck = check(
    'android-studio-mcp',
    'Android Studio MCP',
    input.androidStudioMcpRunning,
    'IDE 诊断服务已连接',
    '建议打开 Android Studio 并启用 MCP 服务',
    'mcp',
    'warning',
  )

  const scenarios = [
    scenario(
      {
        id: 'arkts', icon: '🔧', name: 'Android → ArkTS',
        description: 'HomeTrans 代码、资源与 UI 迁移',
        primaryLabel: '仅生码与编译', completeLabel: '完整 UI 与真机验收',
      },
      [agentCheck, skillsCheck(input.skillNames, input.requiredSkillNames ?? ARKTS_SKILLS), homegraphCheck, devecoCheck],
      [hdcCheck, deviceCheck, visionCheck, e2eModelCheck],
    ),
    scenario(
      {
        id: 'kmp', icon: '📦', name: 'Android → KMP',
        description: '分析、迁移、代码验证与功能测试',
        primaryLabel: '代码迁移与验证', completeLabel: '完整迁移与自动化测试',
      },
      [agentCheck, skillsCheck(input.skillNames, input.requiredSkillNames ?? KMP_SKILLS), homegraphCheck],
      [androidStudioMcpCheck, e2eModelCheck, hdcCheck, deviceCheck],
    ),
    scenario(
      {
        id: 'd2c-arkui', icon: '🖌', name: 'Figma → ArkUI',
        description: '设计稿解析、ArkUI 生成与还原度评测',
        primaryLabel: '生成与构建', completeLabel: '完整还原度评测',
      },
      [agentCheck, skillsCheck(input.skillNames, input.requiredSkillNames ?? D2C_ARKUI_SKILLS), figmaCheck, devecoCheck],
      [visionCheck],
    ),
    scenario(
      {
        id: 'd2c-compose', icon: '🎨', name: 'Figma → ComposeUI',
        description: '设计稿解析、Compose UI 生成与验证',
        primaryLabel: 'UI 生成', completeLabel: '构建与视觉验证',
      },
      [agentCheck, skillsCheck(input.skillNames, input.requiredSkillNames ?? D2C_COMPOSE_SKILLS), figmaCheck],
      [visionCheck],
    ),
  ]

  const capabilityChecks = [
    agentCheck,
    homegraphCheck,
    homegraphMcpCheck,
    devecoMcpCheck,
    androidStudioMcpCheck,
    devecoCheck,
    hdcCheck,
    deviceCheck,
    visionCheck,
    e2eModelCheck,
    figmaCheck,
  ]

  return { scenarios, capabilityChecks, readyAgentCount: readyAgents.length, readyMcpCount: readyMcpInstances.length }
}
