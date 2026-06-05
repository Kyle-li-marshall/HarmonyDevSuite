export interface TaskRequest {
  task: string
  task_name?: string
  cases?: Record<string, any>[]
  source_plans?: string[]
  source_cases?: string[]
  comparison_group_id?: string
  config_overrides?: Record<string, any>
  prompt_version?: string
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export type TaskResult = 'success' | 'cancelled' | 'failed' | null

export interface TaskStatus {
  task_id: string
  status: 'pending' | 'running' | 'completed' | 'cancelled' | 'failed' | 'interrupted'
  task: string
  task_name?: string | null
  cases?: Record<string, any>[] | null
  source_plans?: string[] | null
  source_cases?: string[] | null
  created_at: string
  updated_at: string
  result?: TaskResult
  error_message?: string | null
  report_dir?: string | null
  task_dir?: string | null
  total_cases?: number
  completed_cases?: number
  pass_count?: number
  fail_count?: number
  current_exec_index?: number
  accuracy?: number | null
  case_result?: 'PASS' | 'FAIL' | 'UNKNOWN' | null
  comparison_group_id?: string | null
}

export interface AppConfig {
  agent_mode: string
  unified_model: {
    name: string
    base_url: string
    api_key: string
    provider: string
    temperature: number
    top_p: number
    frequency_penalty: number
  }
  device: {
    device_sn: string | null
    ip: string
    port: number
    device_log_level: string
  }
  agent: {
    max_steps: number
    lang: string
    verbose: boolean
    enable_preprocess: boolean
    debug_mode: string | null
    default_task: string
  }
}

export interface TaskLog {
  log: string
}

export interface LocalConfig {
  agent_mode?: string
  unified_model?: {
    name?: string
    base_url?: string
    api_key?: string
    provider?: string
    temperature?: number
    top_p?: number
    frequency_penalty?: number
  }
  device?: {
    device_sn?: string | null
    ip?: string
    port?: number
    device_log_level?: string
  }
  agent?: {
    max_steps?: number
    lang?: string
    verbose?: boolean
    enable_preprocess?: boolean
    debug_mode?: string | null
    default_task?: string
  }
}

export interface BatchPlanRequest {
  category: string
  testcases_path: string
  task_dir?: string
  config?: string
  start_index?: number
}

export interface BatchPlan {
  plan_id: string
  category: string
  testcases_path: string
  created_at: string
  updated_at: string
}

export interface BatchPlanDetail extends BatchPlan {
  cases: BatchCaseResult[]
}

export interface CaseAnnotation {
  human_result: 'PASS' | 'FAIL'
  accuracy: 'accurate' | 'inaccurate' | 'unconfirmed'
  note: string
  annotated_at?: string
}

export interface BatchCaseResult {
  exec_index: number
  uuid: string
  case_name: string
  category: string
  test_steps: string
  status: 'PASS' | 'FAIL' | 'UNKNOWN' | 'pending' | 'running'
  duration_seconds: number
  reason?: string
  report_dir?: string
  start_time?: string
  end_time?: string
  annotation?: CaseAnnotation
}

export interface PlanResource {
  filename: string
  category: string
  total_cases: number
  bundles: string[]
  last_run_status?: 'PASS' | 'FAIL' | 'UNKNOWN' | null
  last_run_time?: string | null
  total_runs?: number
  pass_rate?: number
  avg_duration?: number
}

export interface PlanResourceDetail {
  filename: string
  category: string
  cases: TestCaseItem[]
  total_cases: number
}

export interface TestCaseItem {
  app_name: string
  bundle_name: string
  original_content: string
  test_steps: string
  domain: string
}

export interface CreatePlanResourceRequest {
  category: string
  cases: Omit<CaseItem, '_source' | '_index'>[]
}

export const VALID_DOMAINS = ['AICoding', 'arkweb', 'vmall', '知乎', '抖音', 'SimpleTest'] as const
export type Domain = typeof VALID_DOMAINS[number]

export interface CaseItem {
  uuid?: string
  app_name: string
  bundle_name: string
  original_content: string
  test_steps: string
  domain: Domain
  _source?: string
  _index?: number
  annotation?: CaseAnnotation
  pass_rate?: number
  total_runs?: number
  avg_duration?: number
}

export interface CreateCaseRequest {
  app_name: string
  bundle_name: string
  original_content: string
  test_steps: string
  domain: Domain
}

export interface AIParsedCase {
  app_name: string
  bundle_name: string
  original_content: string
  test_steps: string
}

export interface ReportEvent {
  event_type: string
  timestamp: string
  content: string
  step_number?: number | null
  data?: Record<string, any> | null
  screenshot_path?: string | null
  screenshot_url?: string | null
}

export interface StepToken {
  step: number
  source: string
  timestamp: string
  input_tokens: number
  output_tokens: number
  total_tokens: number
  reasoning_tokens: number
  cached_tokens: number
}

export interface ReportData {
  test_case: string
  task: string
  start_time: string | null
  end_time: string | null
  total_tokens: Record<string, number>
  step_tokens?: StepToken[]
  events: ReportEvent[]
}

export interface CaseExecutionRun {
  plan_id: string
  category: string
  exec_index: number
  status: string
  duration_seconds: number
  start_time: string
  end_time: string
  reason: string
}

export interface CaseExecutionHistory {
  total_runs: number
  pass_count: number
  fail_count: number
  pass_rate: number
  avg_duration: number
  max_duration: number
  min_duration: number
  total_tokens: number
  avg_tokens: number
  max_tokens: number
  last_run: CaseExecutionRun | null
  runs: CaseExecutionRun[]
}

export interface PlanResourceUpdateRequest {
  category?: string
  cases?: TestCaseItem[]
}

export interface ErrorOccurrence {
  plan_id: string | null
  category: string
  case_name: string
  exec_index: number
  start_time: string
  reason: string
}

export interface AggregatedError {
  reason: string
  count: number
  percentage: number
  occurrences: ErrorOccurrence[]
}

export interface ErrorAggregation {
  total_failures: number
  error_groups: number
  errors: AggregatedError[]
}

export interface DailyTaskStat {
  date: string
  total: number
  completed: number
  failed: number
}

export interface DailyCaseStat {
  date: string
  total: number
  pass: number
  fail: number
  unknown: number
}

export interface DurationBucket {
  label: string
  count: number
}

export interface AnalyticsTrends {
  daily_tasks: DailyTaskStat[]
  daily_cases: DailyCaseStat[]
  duration_distribution: DurationBucket[]
  status_distribution: { PASS: number; FAIL: number; UNKNOWN: number }
}

export interface AnalyticsOverview {
  total_tasks: number
  completed_tasks: number
  failed_tasks: number
  total_plans: number
  total_cases_executed: number
  total_pass: number
  total_fail: number
  pass_rate: number
  avg_duration: number
}

export interface DeviceInfo {
  device_sn: string
  ip: string
  port: number
  is_current: boolean
  status: 'online' | 'offline' | 'unknown'
  model: string
  detail: string
}

export interface DeviceListResponse {
  devices: DeviceInfo[]
  hdc_available: boolean
  hdc_detail?: string
}

export interface WsMessage {
  event: string
  data: Record<string, any>
}

export interface AnalysisSuggestion {
  issue: string
  suggestion: string
  priority: 'high' | 'medium' | 'low'
}

export interface AnalysisResult {
  score: number
  summary: string
  execution_pros: string[]
  execution_cons: string[]
  prompt_suggestions: AnalysisSuggestion[]
  code_suggestions: AnalysisSuggestion[]
  token_usage?: Record<string, number>
}

export interface VariantConfig {
  variant_name: string
  prompt_version?: string
  model_overrides?: {
    unified_model_name?: string
    unified_temperature?: number
    unified_top_p?: number
    unified_frequency_penalty?: number
  }
}

export interface ComparisonGroupRequest {
  group_name: string
  variants: VariantConfig[]
  task: string
  task_name?: string
  cases?: Record<string, any>[]
  source_plans?: string[]
  source_cases?: string[]
}

export interface ComparisonGroup {
  group_id: string
  group_name: string
  variant_configs: VariantConfig[]
  task_ids: string[]
  status: 'pending' | 'running' | 'completed' | 'partial' | 'failed'
  created_at: string
  updated_at: string
}

export interface AnalysisPrompt {
  id: string
  name: string
  category: 'case' | 'task'
  content: string
  is_default: boolean
  created_at: string
  updated_at: string
}

export interface ApiRecordSummary {
  id: number
  run_id: string | null
  step_number: number | null
  timestamp: string
  model: string
  source: string
  is_stream: boolean
  duration_ms: number
  prompt_tokens: number | null
  completion_tokens: number | null
  total_tokens: number | null
  error: string | null
  response_truncated: boolean
  request_preview: string
  response_preview: string
}

export interface ApiRecordDetail {
  id: number
  run_id: string | null
  step_number: number | null
  timestamp: string
  model: string
  source: string
  is_stream: boolean
  duration_ms: number
  prompt_tokens: number | null
  completion_tokens: number | null
  total_tokens: number | null
  error: string | null
  response_truncated: boolean
  request_params: Record<string, any>
  response_data: Record<string, any>
}

export interface ApiRecordListResponse {
  records: ApiRecordSummary[]
  total: number
  page: number
  page_size: number
}