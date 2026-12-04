// ── 四层空间站架构：Root → 项目 → 场景 → 任务 ────────────────────────────

/** Root 工作目录 — 用户创建的顶层空间站 */
export interface RootWorkspace {
  id: string
  name: string
  root_path: string                          // D:\harmony_suit_workspace
  created_at: string
  updated_at: string
  project_workspaces: ProjectWorkspace[]
}

/** 项目类型 */
export type ProjectType = 'android' | 'harmony' | 'other'

/** 项目空间站 — 绑定项目名称和路径，L2 */
export interface ProjectWorkspace {
  id: string
  root_id: string
  name: string                               // newpipe
  project_type: ProjectType                  // 项目类型：安卓/鸿蒙/其它
  source_project_path: string                // 源工程路径
  target_project_path: string | null         // 目标工程路径（部分场景可为 null）
  created_at: string
  scenario_workspaces: ScenarioWorkspace[]
}

/** 场景空间站 — 每种场景一个，创建任务时懒初始化 Agent 配置，L3 */
export interface ScenarioWorkspace {
  id: string
  project_workspace_id: string
  scenario_id: string                        // full-migration-android-to-kmp
  workspace_path: string                     // root_path/project_name/scenario_id
  task_workspaces: TaskWorkspace[]
}

/** 任务空间站 — 一次任务执行，含产物目录，L4 */
export interface TaskWorkspace {
  id: string                                 // task-15a6c71
  scenario_workspace_id: string
  name: string
  workspace_path: string
  status: TaskStatus
  output_path: string                        // workspace_path/output
  created_at: string
  started_at: string | null
  ended_at: string | null
}

export type CodingAgentType = 'opencode' | 'copilot' | 'dsh' | 'jiuwenswarm' | 'deveco-coder'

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
  hint?: string
  category: string
  group: string
  enabled: boolean
  listed: boolean
  availability_reason: string | null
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
  inputs: Record<string, WorkflowValueSpec>
  custom: boolean
  available_skills: string[]
  available_subagents: string[]
}

export interface PipelineNode {
  id: string
  name: string
  type?: 'agent' | 'command' | null
  skill: string | null
  subagent_type: string | null
  description: string
  inputs: Record<string, WorkflowValueSpec>
  outputs: Record<string, WorkflowOutputSpec>
  prompt: string
  agent: {
    adapter?: string
    skill?: string
    requires?: string[]
  }
  command?: string | null
  gates: Record<string, unknown>
  remediation?: {
    back_to: string
    label?: string
    max_rounds: number
    decision: {
      output: string
      json_pointer: string
      outcomes: {
        succeeded: string[]
        remediate: string[]
        blocked: string[]
        failed: string[]
      }
    }
  } | null
  timeout?: number | null
  depends_on: string[]
  status: NodeStatus
  started_at: string | null
  ended_at: string | null
  duration_seconds: number | null
  error_message?: string | null
  stdout_lines?: string[]
}

export interface WorkflowValueSpec {
  path?: string
  type?: 'any' | 'path' | 'file' | 'directory' | 'json' | 'text' | 'glob' | 'boolean'
  required?: boolean
  default?: unknown
  ui?: WorkflowInputUiSpec
}

export interface WorkflowInputUiSpec {
  label?: string
  description?: string
  placeholder?: string
  example?: string
  example_label?: string
  component?: string
  options?: Array<
    string
    | number
    | boolean
    | { label: string; value: unknown }
  >
  runtime_requirement?: {
    capability: string
    when: unknown
  }
}

export interface WorkflowOutputSpec {
  path: string
  type?: 'file' | 'directory' | 'json' | 'text'
  required?: boolean
  label?: string
}

export type NodeStatus =
  | 'pending'
  | 'ready'
  | 'in_progress'
  | 'completed'
  | 'succeeded'
  | 'failed'
  | 'blocked'
  | 'skipped'
  | 'cancelled'
  | 'interrupted'

export interface TaskExecution {
  id: string
  scenario_id: string | null
  scenario_name: string | null
  status: TaskStatus
  pipeline: Pipeline
  android_project_path: string
  target_project_path: string
  assets_output_path: string | null
  report_output_path: string | null
  single_test_case: string | null
  batch_test_cases: string | null
  device_sn: string | null
  device_sns: string[] | null
  coding_agent_type: CodingAgentType
  workflow_inputs: Record<string, unknown>
  selected_node_ids: string[] | null
  report_language: 'zh' | 'en'
  created_at: string
  started_at: string | null
  ended_at: string | null
}

export type TaskStatus = 'created' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled' | 'interrupted'

export interface TaskSummary {
  id: string
  scenario_id: string | null
  scenario_name: string | null
  status: TaskStatus
  created_at: string
  duration_seconds: number | null
  completed_nodes: number
  total_nodes: number
  execution_outcome: string | null  // "passed" | "failed" | null
}

export interface WsMessage {
  type: string
  task_id: string
  node_id?: string
  status?: string
  line?: string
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
  event?: Record<string, unknown>
  controller_node_id?: string
  back_to_node_id?: string
  round?: number
  max_rounds?: number
  verdict?: string | null
  outcome?: string | null
  feedback_path?: string | null
  remediation_states?: Record<string, unknown>
  timestamp?: string
}

export interface WsNodeInit {
  id: string
  name: string
  status: NodeStatus
  remediation?: {
    back_to: string
    label?: string
    max_rounds: number
    decision: {
      output: string
      json_pointer: string
      outcomes: {
        succeeded: string[]
        remediate: string[]
        blocked: string[]
        failed: string[]
      }
    }
  } | null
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
  enable_result_review?: boolean
  review_enabled?: boolean
  review_status?: string | null
  review_summary?: Record<string, unknown> | null
  review_summary_path?: string | null
  review_report_path?: string | null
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
  review_enabled?: boolean
  review_status?: string | null
  review_summary_path?: string | null
  review_report_path?: string | null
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

export interface MultiCauseChainItem {
  signal_type: string
  observation: string
  evidence_ref: string
}

export interface RootCause {
  observation: string
  attribution: string
  multi_cause_chain?: MultiCauseChainItem[]
}

export interface CandidateDeviation {
  step: number
  summary: string
  deviation_type: string
  evidence_refs: string[]
}

export interface FailureLocalization {
  failed_business_step: number | null
  first_deviation_step: number
  blocking_step: number
  first_deviation_summary: string
  expected_state: string
  actual_state: string
  deviation_type: string
  candidate_deviations: CandidateDeviation[]
  evidence_refs: string[]
}

export interface EvidenceChainItem {
  source_type: string
  source_trust: string
  source_purpose: string
  key: string
  description: string
}

export interface MacroJudgment {
  page_identity_match: boolean
  blocking_dialog: boolean
  abnormal_state: boolean
}

export interface AgentOperationFindings {
  step_skipped: boolean
  wrong_target_steps: number[]
  recovery_steps: number[]
  pairing_anomaly: boolean
  reasoning_sound: boolean
  final_judgment_corroborated: boolean
  false_pass_suspected: boolean
  false_fail_suspected: boolean
  notes: string
}

export interface T95SpotCheck {
  step: number
  anchor: string
  found: string
  matches_t7_claim: boolean
}

export interface TestCaseResult {
  exec_index: number
  uuid: string
  spec: string
  case_name: string
  category: string
  test_steps: string
  report_dir: string
  case_dir?: string
  html_path?: string
  report_status?: 'generated' | 'report_missing' | string
  start_time: string
  end_time: string
  duration_seconds: number
  status: string
  return_code: number
  reason: string
  original_status?: string
  original_reason?: string
  review_status?: string
  review_reason?: string
  review_signal?: string
  review_error?: string
  display_reason?: string
  evidence_package_path?: string
  review_summary_path?: string
  review_report_path?: string
  root_cause?: RootCause
  disposition?: string
  root_cause_category_level2?: string
  failure_localization?: FailureLocalization
  evidence_chain?: EvidenceChainItem[]
  macro_judgment?: MacroJudgment
  agent_operation_findings?: AgentOperationFindings
  t95_spot_checks?: T95SpotCheck[]
  t95_flags?: Array<string | { code?: string; message?: string } | Record<string, unknown>>
  escalate_to_human?: boolean
}

export interface TestReportDetail {
  exec_id: string
  summary: any
  cases: TestCaseResult[]
  review_enabled?: boolean
  review_status?: string | null
  review_summary?: Record<string, unknown> | null
  review_summary_path?: string | null
  review_report_path?: string | null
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
  video_enable?: boolean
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
    figma?: {
      token: string
      token_configured?: boolean
    }
    // Cangjie (仓颉) full-migration scenario config. Secret fields carry only a
    // *_configured flag (never the value), per SEC-03.
    cangjie?: {
      deveco_home: string
      deveco_cangjie_path: string
      cangjie_stdx_path: string
      context7_api_key: string
      context7_api_key_configured?: boolean
      autotest_api_key: string
      autotest_api_key_configured?: boolean
      hometrans_tool_path: string
      plugin_root: string
      device_sn: string
      glm_api_key: string
      glm_api_key_configured?: boolean
      glm_base_url: string
      glm_model_name: string
      adb_path: string
      gradle_java_home: string
    }
  }
  autotest: {
    agent_mode: 'single' | 'layered' | string
    unified_model: ModelRuntimeConfig
    decision_model: ModelRuntimeConfig
    execute_model: ModelRuntimeConfig
    verify_model: ModelRuntimeConfig
  }
  paths?: {
    runtime: string
    autotest: string
  }
}

export type McpTransport = 'stdio' | 'sse' | 'streamable-http'
export type McpHealthStatus = 'unknown' | 'ready' | 'configured' | 'unavailable'

export interface AndroidStudioMcpStatus {
  running: boolean
  endpoint: string
  transport: 'sse' | 'streamable-http'
  detail: string
  diagnostics: string[]
}

export interface McpTemplate {
  id: string
  name: string
  category: string
  description: string
  transport: McpTransport
  command: string
  args: string[]
  url?: string
  envKeys: string[]
  tools?: Array<{
    name: string
    description: string
    input?: string
    fileTypes?: string[]
  }>
  toolCount?: number
  icon: string
}

export interface McpInstance {
  id: string
  templateId?: string | null
  name: string
  description: string
  transport: McpTransport
  command: string
  args: string[]
  url: string
  env: Record<string, string>
  configuredEnvKeys?: string[]
  enabled: boolean
  scope: 'global' | 'project' | 'scenario'
  agentType?: 'opencode' | 'deveco-code'
  projectPath?: string
  configPath?: string
  healthStatus: McpHealthStatus
  healthDetail: string
  lastCheckedAt?: number
}

export interface McpAgentTarget {
  id: 'opencode' | 'deveco-code'
  name: string
  installed: boolean
  executable: string
  supportsGlobal: boolean
  supportsProject: boolean
  devecoCliInstalled: boolean
  devecoCliExecutable: string
  devecoReady: boolean
  devecoDetail: string
}

export interface McpBinding {
  scenarioId: string
  instanceIds: string[]
  updatedAt?: number
}

export interface McpLibraryData {
  templates: McpTemplate[]
  instances: McpInstance[]
  bindings: McpBinding[]
}

// ── Node Session Trace ─────────────────────────────────────────────────

export interface TracePart {
  type: string
  text?: string
  truncated?: boolean
  tool?: string
  status?: string
  title?: string
  input?: unknown
  output?: unknown
  error?: unknown
  input_truncated?: boolean
  output_truncated?: boolean
  duration_seconds?: number
}

export interface TraceMessage {
  id: string
  role: string
  agent?: string
  created_at?: string | number
  timestamp?: string | null
  duration_seconds?: number | null
  step_id?: string
  tokens?: { input: number; output: number; reasoning: number } | null
  round?: number
  tool_calls_count?: number
  tool_calls_duration_seconds?: number
  llm_steps_count?: number
  llm_tokens?: { input: number; output: number; reasoning: number } | null
  prompt?: string | null
  prompt_skill?: string | null
  diagnostics?: TraceDiagnostic[]
  parts: TracePart[]
}

export interface TraceDiagnostic {
  level: string
  message: string
  timestamp?: string | null
}

export interface TracePrompt {
  raw: string
  loaded_skill: string | null
  loaded_skill_path: string | null
  companion_agents_available: string[]
}

export interface TraceTimings {
  tool_calls_count?: number
  tool_calls_duration_seconds?: number
  llm_steps_count?: number
  llm_tokens?: { input: number; output: number; reasoning: number }
  session_id?: string
}

export interface NodeTrace {
  node_id: string
  node_type: string
  adapter: string | null
  session_id: string | null
  started_at: string | null
  finished_at: string | null
  duration_seconds: number | null
  exit_code: number | null
  trace_source: 'agent_sqlite' | 'protocol_jsonl'
  trace_completeness: 'full' | 'partial'
  skills: { name: string; path: string }[]
  mcp_servers: { name: string; enabled?: boolean }[]
  companion_agents: { name: string; source: string }[]
  timings: TraceTimings
  prompt?: TracePrompt
  messages: TraceMessage[]
}
