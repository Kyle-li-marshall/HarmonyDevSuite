export type CodingAgentType = 'opencode' | 'jiuwenswarm' | 'deveco-coder'

export interface AgentStatus {
  agent_type: CodingAgentType
  installed: boolean
  ready: boolean
  version: string | null
  path: string | null
  error: string | null
}

export interface Scenario {
  id: string
  name: string
  icon: string
  color: string
  description: string
  category: string
  group: string
  supported_agents: string[]
  inputs: string[]
  outputs: string[]
  pipeline: Pipeline
}

export interface ScenarioGroup {
  group: string
  category: string
  scenarios: Scenario[]
}

export interface Pipeline {
  nodes: PipelineNode[]
  custom: boolean
  available_skills: string[]
  available_subagents: string[]
}

export interface PipelineNode {
  id: string
  name: string
  skill: string | null
  subagent_type: string | null
  description: string
  is_loop: boolean
  max_rounds: number
  sub_nodes: PipelineNode[]
  depends_on: string[]
  loop_back_to: string | null
  loop_label: string | null
  status: NodeStatus
  started_at: string | null
  ended_at: string | null
  duration_seconds: number | null
  is_loop_node?: boolean
  current_round?: number
  display_round?: number
  error_message?: string | null
  stdout_lines?: string[]
}

export type NodeStatus = 'pending' | 'in_progress' | 'completed' | 'failed' | 'skipped'

export interface TaskExecution {
  id: string
  scenario_id: string | null
  scenario_name: string | null
  status: TaskStatus
  pipeline: Pipeline
  android_project_path: string
  target_project_path: string
  assets_output_path: string | null
  coding_agent_type: CodingAgentType
  created_at: string
  started_at: string | null
  ended_at: string | null
}

export type TaskStatus = 'created' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled'

export interface TaskSummary {
  id: string
  scenario_id: string | null
  scenario_name: string | null
  status: TaskStatus
  created_at: string
  duration_seconds: number | null
  completed_nodes: number
  total_nodes: number
}

export interface WsMessage {
  type: string
  task_id: string
  node_id?: string
  node_ids?: string[]
  status?: string
  line?: string
  round?: number
  max_rounds?: number
  duration_seconds?: number
  nodes?: WsNodeInit[]
  pid?: number
  agent_type?: string
  started_at?: string
  processes?: ProcessInfo[]
  progress?: TestExecutionProgress
  error?: string
  total_cases?: number
  summary?: any
  direct_nodes?: { id: string; name: string }[]
}

export interface WsNodeInit {
  id: string
  name: string
  status: NodeStatus
  is_loop: boolean
  max_rounds?: number
  current_round: number
  display_round?: number
  sub_nodes: { id: string; name: string; status: NodeStatus }[]
}

export interface CustomNodeTemplate {
  id: string
  name: string
  skill: string | null
  subagent_type: string | null
  description: string
  is_loop: boolean
  max_rounds: number
}

export interface PromptPreviewResponse {
  agent_type: string
  agent_available: boolean
  agent_path: string | null
  prompts: PromptPreviewItem[]
  e2e_prompt: string
}

export interface PromptPreviewItem {
  node_id: string
  node_name: string
  skill: string | null
  subagent_type: string | null
  prompt: string
}

export interface ProcessInfo {
  pid: number
  task_id: string
  agent_type: string
  status: 'running' | 'terminated' | 'killed'
  started_at: string
}

export interface TaskArtifact {
  node_id: string
  label: string
  path: string
  name: string
  size: number
  modified_at: number
  type: 'apk' | 'aab' | 'hap' | 'har' | 'ipa' | 'so' | 'klib' | 'framework' | 'text' | 'data' | 'report' | 'image' | 'file'
  platform: 'android' | 'harmony' | 'ios' | 'common'
  is_text: boolean
  is_directory: boolean
  origin: 'current' | 'existing'
  is_current: boolean
}

export interface TaskArtifactsResponse {
  task_id: string
  target_root: string
  started_at: string | null
  artifacts: Record<string, TaskArtifact[]>
}

export interface IntentItem {
  id: string
  feature_path?: string
  description?: string
  steps_preview?: string
  depends_on_setup?: string[]
  reason?: string
}

export interface DomainGroup {
  domain: string
  independent: IntentItem[]
  setup: IntentItem[]
  dependent: IntentItem[]
  blocked: IntentItem[]
}

export interface IntentsSummary {
  statistics: { total: number; independent: number; setup: number; dependent: number; blocked: number; function_points: number }
  app_package_name: string
  domains: DomainGroup[]
}

export interface TestExecutionProgress {
  executed: number
  pass: number
  fail: number
  unknown: number
}

export interface TestExecutionStatus {
  task_id: string
  status: 'running' | 'completed' | 'failed' | 'cancelled'
  total_cases: number
  progress: TestExecutionProgress
  started_at: string | null
  ended_at: string | null
  summary: any
  reports_dir: string | null
}

export interface TestReportSummary {
  exec_id: string
  timestamp: string
  total_cases: number
  pass_count: number
  fail_count: number
  unknown_count: number
  pass_rate: string
  start_time?: string | null
  end_time?: string | null
  avg_duration?: number | string | null
  category: string
  case_count: number
  status: 'running' | 'completed' | 'failed'
}

export interface TestReportCase {
  uuid?: string
  case_name?: string
  status?: 'PASS' | 'FAIL' | 'UNKNOWN' | string
  duration?: number
  report_dir?: string
  html_report?: string
  error?: string
  [key: string]: any
}

export interface TestCaseResult {
  exec_index: number
  uuid: string
  spec: string
  case_name: string
  category: string
  test_steps: string
  report_dir: string
  start_time: string
  end_time: string
  duration_seconds: number
  status: string
  return_code: number
  reason: string
}

export interface TestReportDetail {
  exec_id: string
  summary: any
  cases: TestCaseResult[]
}

export interface ModelRuntimeConfig {
  enabled?: boolean
  name: string
  base_url: string
  api_key: string
  api_key_configured?: boolean
  provider: string
  max_steps?: number
  temperature?: number
  top_p?: number
  frequency_penalty?: number
  max_tokens?: number
}

export interface EnvironmentConfig {
  platform: {
    tools: {
      hdc_path: string
      deveco_path: string
    }
    autotest: {
      hypium_mcp_startup_timeout_seconds: number
    }
    kmp_benchmark?: {
      suite_path?: string
      workspace_root?: string
    }
    ui_visual_alignment?: {
      multimodal_model: ModelRuntimeConfig
    }
  }
  autotest: {
    agent_mode: 'single' | 'layered' | string
    unified_model: ModelRuntimeConfig
    decision_model: ModelRuntimeConfig
    execute_model: ModelRuntimeConfig
  }
  paths?: {
    runtime: string
    autotest: string
  }
}
