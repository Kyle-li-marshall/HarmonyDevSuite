import axios, {
  AxiosHeaders,
  type AxiosError,
  type InternalAxiosRequestConfig,
} from 'axios'
import type { Scenario, ScenarioGroup, TaskExecution, TaskSummary, CodingAgentType, AgentStatus, ProcessInfo, TaskArtifactsResponse, IntentsSummary, TestExecutionStatus, TestReportDetail, TestReportSummary, EnvironmentConfig, McpLibraryData, McpInstance, McpAgentTarget, AndroidStudioMcpStatus, NodeTrace } from '../types'
import {
  getSessionToken,
  refreshSessionToken,
  requiresSessionToken,
  SESSION_HEADER,
} from './session'

const api = axios.create({ baseURL: '/api' })

type SessionRetryConfig = InternalAxiosRequestConfig & {
  __suiteSessionRetried?: boolean
}

api.interceptors.request.use(async (config) => {
  if (!requiresSessionToken(config.method)) return config

  const headers = AxiosHeaders.from(config.headers)
  headers.set(SESSION_HEADER, await getSessionToken())
  config.headers = headers
  return config
})

api.interceptors.response.use(undefined, async (
  error: AxiosError<{ detail?: string }>,
) => {
  const config = error.config as SessionRetryConfig | undefined
  const isRejectedSession = error.response?.status === 401
    && error.response.data?.detail === 'Missing or invalid session token'

  if (
    !config
    || !requiresSessionToken(config.method)
    || !isRejectedSession
    || config.__suiteSessionRetried
  ) {
    return Promise.reject(error)
  }

  config.__suiteSessionRetried = true
  const headers = AxiosHeaders.from(config.headers)
  const rejectedHeader = headers.get(SESSION_HEADER)
  const rejectedToken = typeof rejectedHeader === 'string'
    ? rejectedHeader
    : undefined
  headers.set(SESSION_HEADER, await refreshSessionToken(rejectedToken))
  config.headers = headers
  return api.request(config)
})

export const getScenarios = () => api.get<Scenario[]>('/scenarios')
export const getProjects = () => api.get<Array<{ id: string; name: string; path: string; app_type?: string; project_category?: string }>>('/projects')
export const getScenarioGroups = () => api.get<ScenarioGroup[]>('/scenarios/groups')
export const getScenario = (id: string) => api.get<Scenario>(`/scenarios/${id}`)
export interface CreateTaskPayload {
  scenario_id: string
  android_project_path: string
  target_project_path: string
  assets_output_path?: string
  report_output_path?: string
  single_test_case?: string
  batch_test_cases?: string
  device_sn?: string
  device_sns?: string[]
  max_rounds_review?: number
  max_rounds_test?: number
  skip_test?: boolean
  coding_agent_type: CodingAgentType
  custom_prompt?: string
  selected_nodes?: string[]
  project_id?: string
  report_language?: 'zh' | 'en'
  workflow_inputs?: Record<string, unknown>
}

export const createTask = (data: CreateTaskPayload) =>
  api.post<TaskExecution>('/tasks', data)
export const getTasks = () => api.get<TaskSummary[]>('/tasks')
export const getTask = (id: string) => api.get<TaskExecution>(`/tasks/${id}`)
export const deleteTask = (id: string) => api.delete<{ status: string; task_id: string }>(`/tasks/${id}`)
export const startTask = (id: string) => api.post(`/tasks/${id}/start`)
export const resumeTaskFromFailed = (id: string) => api.post(`/tasks/${id}/resume-from-failed`)
export const cancelTask = (id: string) => api.post(`/tasks/${id}/cancel`)
export const getStdout = (taskId: string, nodeId: string) => api.get(`/tasks/${taskId}/stdout/${nodeId}`)
export const getStdoutPaged = (taskId: string, nodeId: string, page: number, pageSize: number) =>
  api.get(`/tasks/${taskId}/stdout/${nodeId}`, { params: { page, page_size: pageSize } })
export const getTaskArtifact = (taskId: string, artifactType: string, lang?: string) =>
  api.get(`/tasks/${taskId}/artifacts/${artifactType}`, { params: lang ? { lang } : {} })
export const getFeatureTreeSource = (lang?: string) =>
  api.get<{ source_path: string; data: any; modified_time: string | null }>('/tasks/feature-tree-source', { params: lang ? { lang } : {} })
export const getFeatureTreeFromProject = (androidPath: string, lang?: string) =>
  api.get<{ source_path: string; data: any; modified_time: string | null }>('/tasks/feature-tree-from-project', { params: { android_path: androidPath, ...(lang ? { lang } : {}) } })
export const getAgentStatusAll = () => api.get<AgentStatus[]>('/agents/status')
export const getAgentStatus = (agentType: CodingAgentType) => api.get<AgentStatus>(`/agents/status/${agentType}`)
export const installAgent = (agentType: CodingAgentType) => api.post<AgentStatus>(`/agents/install/${agentType}`)
export const validateAgent = (agentType: CodingAgentType) => api.post<AgentStatus>(`/agents/validate/${agentType}`)
export function createStdoutSSEUrl(taskId: string, nodeId: string) {
  return `/api/tasks/${taskId}/stream/${nodeId}`
}
export const getNodeTrace = (taskId: string, nodeId: string) =>
  api.get<NodeTrace>(`/tasks/${taskId}/trace/${nodeId}`)

export const getTaskProcesses = (taskId: string) => api.get<{ processes: ProcessInfo[] }>(`/tasks/${taskId}/processes`)
export const killTaskProcess = (taskId: string) => api.post<{ killed: number[]; count: number }>(`/tasks/${taskId}/kill-process`)
export const getTaskArtifacts = (taskId: string) => api.get<TaskArtifactsResponse>(`/tasks/${taskId}/artifacts`)
export function createArtifactUrl(taskId: string, path: string) {
  return `/api/tasks/${taskId}/artifacts/file?path=${encodeURIComponent(path)}`
}

/**
 * Path-based artifact URL. Use this for HTML files so that relative URLs
 * inside the HTML (e.g. <img src="assets/figma/1.png">) resolve correctly
 * against the URL path instead of being interpreted as sibling routes.
 */
export function createArtifactRawUrl(taskId: string, path: string) {
  // Encode each path segment while preserving slashes
  const encoded = path.split('/').map(encodeURIComponent).join('/')
  return `/api/tasks/${taskId}/artifacts/raw/${encoded}`
}

// Skill editor APIs
export const getSkills = () => api.get<any>('/skills')
export const getSkillFiles = (category: string, skillName: string) =>
  api.get<{ files: { path: string; name: string; size: number; is_editable: boolean }[] }>(
    `/skills/${encodeURIComponent(category)}/${encodeURIComponent(skillName)}/files`,
  )
export const readSkillFile = (category: string, skillName: string, filePath: string) =>
  api.get<{ content: string; path: string; size: number }>(
    `/skills/${encodeURIComponent(category)}/${encodeURIComponent(skillName)}/files/${filePath.split('/').map(encodeURIComponent).join('/')}`,
  )
export const writeSkillFile = (category: string, skillName: string, filePath: string, content: string) =>
  api.put<{ success: boolean; path: string; size: number }>(
    `/skills/${encodeURIComponent(category)}/${encodeURIComponent(skillName)}/files/${filePath.split('/').map(encodeURIComponent).join('/')}`,
    { content },
  )
export const updateSkillMeta = (category: string, skillName: string, data: { new_name?: string; new_category?: string; description?: string }) =>
  api.put<{ success: boolean; changes: string[]; name: string; category: string }>(
    `/skills/${encodeURIComponent(category)}/${encodeURIComponent(skillName)}/meta`,
    data,
  )

export const getSubAgentFiles = (subagentName: string) =>
  api.get<{ files: { path: string; name: string; size: number; is_editable: boolean }[] }>(`/subagents/${subagentName}/files`)
export const readSubAgentFile = (subagentName: string, filePath: string) =>
  api.get<{ content: string; path: string; size: number }>(`/subagents/${subagentName}/files/${filePath}`)

export const downloadSkill = (category: string, skillName: string) =>
  api.get(`/skills/${category}/${skillName}/download`, { responseType: 'blob' })

export interface PullSkillParams {
  platform: string
  name: string
  repository: string
  remote_id?: string
  subdir?: string
  force?: boolean
}

export interface PullSkillResult {
  success: boolean
  name: string
  source: string
  path: string
}

export const pullSkill = (params: PullSkillParams) =>
  api.post<PullSkillResult>('/skills/pull', params)

export interface PullSkillStreamCallbacks {
  onProgress?: (progress: number, message: string) => void
}

export async function pullSkillStream(
  params: PullSkillParams,
  callbacks: PullSkillStreamCallbacks = {},
): Promise<PullSkillResult> {
  const token = await getSessionToken()
  const response = await fetch('/api/skills/pull', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      [SESSION_HEADER]: token,
    },
    body: JSON.stringify(params),
  })

  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const err = await response.json()
      detail = err.detail || detail
    } catch { /* ignore */ }
    throw new Error(detail)
  }

  if (!response.body) throw new Error('Response has no body')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let result: PullSkillResult | null = null
  let error: string | null = null

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    const lines = buffer.split('\n')
    buffer = lines.pop() || ''

    for (const line of lines) {
      if (!line.startsWith('data: ')) continue
      const json = line.slice(6).trim()
      if (!json) continue
      const data = JSON.parse(json)
      if (data.error) {
        error = data.error
        break
      }
      if (data.progress !== undefined) {
        callbacks.onProgress?.(data.progress, data.message || '')
      }
      if (data.result) {
        result = {
          success: true,
          name: data.result.name,
          source: data.result.source,
          path: data.result.path,
        }
      }
    }
    if (error) break
  }

  if (error) throw new Error(error)
  if (!result) throw new Error('Pull failed: no result received')
  return result
}

// Test execution APIs (driven by TestExecutionService / AutoTestAgent)
export const getTestIntents = (taskId: string, lang?: string) =>
  api.get(`/tasks/${taskId}/test-intents`, { params: lang ? { lang } : {} })
export const getExecutionIntents = (taskId: string, lang?: string) => api.get<IntentsSummary>(`/tasks/${taskId}/test-execution/intents`, { params: lang ? { lang } : {} })
export interface TestExecutionModelOverride {
  name: string
  base_url: string
  api_key?: string
  provider?: string
  temperature?: number
  top_p?: number
  frequency_penalty?: number
}

export const startTestExecution = (taskId: string, selectedIds?: string[], modelOverride?: TestExecutionModelOverride, lang?: string, enableResultReview = true) =>
  api.post<{ status: string; total_cases: number; stats: any }>(`/tasks/${taskId}/test-execution/start`, {
    selected_ids: selectedIds,
    model_override: modelOverride ? { unified_model: modelOverride } : undefined,
    enable_result_review: enableResultReview,
  }, { params: lang ? { lang } : {} })
export const getTestExecutionStatus = (taskId: string) => api.get<TestExecutionStatus>(`/tasks/${taskId}/test-execution/status`)
export const cancelTestExecution = (taskId: string) => api.post(`/tasks/${taskId}/test-execution/cancel`)
export const listTestReports = (taskId: string) => api.get<TestReportSummary[]>(`/tasks/${taskId}/test-execution/reports`)
export const getTestReportDetail = (taskId: string, execId: string) => api.get<TestReportDetail>(`/tasks/${taskId}/test-execution/reports/${execId}`)
export const getCaseHtmlUrl = (taskId: string, execId: string, caseDir: string) =>
  `${api.defaults.baseURL}/tasks/${taskId}/test-execution/reports/${execId}/cases/${encodeURIComponent(caseDir)}/html`
export const getCaseAssetUrl = (taskId: string, execId: string, caseDir: string, p: string) =>
  `${api.defaults.baseURL}/tasks/${taskId}/test-execution/reports/${execId}/cases/${encodeURIComponent(caseDir)}/asset?p=${encodeURIComponent(p)}`
export const getTestReviewArtifactUrl = (taskId: string, execId: string, artifactPath: string) =>
  `${api.defaults.baseURL}/tasks/${taskId}/test-execution/reports/${execId}/review/${artifactPath.replace(/^review\//, '').split('/').map(encodeURIComponent).join('/')}`
export const getEvidenceAssetUrl = (taskId: string, path: string) =>
  `${api.defaults.baseURL}/tasks/${taskId}/test-execution/evidence-asset?path=${encodeURIComponent(path)}`

export interface DeviceInfo {
  device_sn: string
  name?: string
  model: string
  status: string
  hdc_available?: boolean
  is_emulator?: boolean
}

export const getDevices = () => api.get<{
  devices: DeviceInfo[]
  hdc_available: boolean
  hdc_detail: string
  emulators: DeviceInfo[]
  emulator_available: boolean
  emulator_detail: string
}>('/devices')

export const getEnvironmentConfig = () => api.get<EnvironmentConfig>('/config')
export const updateEnvironmentConfig = (data: EnvironmentConfig) => api.put<EnvironmentConfig>('/config', data)
export interface HomeGraphStatus {
  installed: boolean
  compatible?: boolean
  version: string | null
  detail?: string | null
}
export const getHomeGraphStatus = () => api.get<HomeGraphStatus>('/config/homegraph')
export const installHomeGraph = () => api.post<HomeGraphStatus>('/config/homegraph/install')

export type McpInstancePayload = Omit<McpInstance, 'id' | 'healthStatus' | 'healthDetail' | 'lastCheckedAt' | 'configuredEnvKeys'>
export const getMcpLibrary = () => api.get<McpLibraryData>('/mcp-library')
export const getMcpAgentTargets = () => api.get<McpAgentTarget[]>('/mcp-library/agents')
export const installDevecoCli = () => api.post<{ installed: boolean; executable: string; compatible: boolean; detail: string }>('/mcp-library/deveco-cli/install')
export const installDevecoMcp = (data: { agent: 'opencode' | 'deveco-code'; scope: 'global' | 'project'; projectPath?: string; force?: boolean }) =>
  api.post<McpInstance>('/mcp-library/templates/deveco-cli/install', data)
export const installDeveloperKnowledgeMcp = (data: { agent: 'opencode' | 'deveco-code'; scope: 'global' | 'project'; projectPath?: string; force?: boolean }) =>
  api.post<McpInstance>('/mcp-library/templates/harmonyos-developer-knowledge/install', data)
export const getAndroidStudioMcpStatus = () => api.get<AndroidStudioMcpStatus>('/mcp-library/android-studio/status')
export const probeAndroidStudioMcp = (data: { endpoint: string; transport: AndroidStudioMcpStatus['transport'] }) =>
  api.post<AndroidStudioMcpStatus>('/mcp-library/android-studio/probe', data)
export const installAndroidStudioMcp = (data: { agent: 'opencode' | 'deveco-code'; scope: 'global' | 'project'; projectPath?: string; endpoint?: string; transport?: AndroidStudioMcpStatus['transport']; force?: boolean }) =>
  api.post<McpInstance>('/mcp-library/templates/android-studio/install', data)
export const installHomeGraphMcp = (data: { agent: 'opencode' | 'deveco-code'; force?: boolean }) =>
  api.post<McpInstance>('/mcp-library/templates/homegraph/install', data)
export const createMcpInstance = (data: McpInstancePayload) => api.post<McpInstance>('/mcp-library/instances', data)
export const importMcpInstances = (data: { config: Record<string, any>; scope: 'global' | 'project' | 'scenario'; enabled?: boolean; overwrite?: boolean }) =>
  api.post<{ created: McpInstance[]; updated: McpInstance[]; skipped: string[]; total: number }>('/mcp-library/instances/import', data)
export const updateMcpInstance = (id: string, data: McpInstancePayload) => api.put<McpInstance>(`/mcp-library/instances/${id}`, data)
export const deleteMcpInstance = (id: string) => api.delete(`/mcp-library/instances/${id}`)
export const checkMcpHealth = (id: string) => api.post<McpInstance>(`/mcp-library/instances/${id}/health`)
export const updateMcpBinding = (scenarioId: string, instanceIds: string[]) =>
  api.put(`/mcp-library/bindings/${scenarioId}`, { scenarioId, instanceIds })

export function createScreencastWsUrl(deviceSn: string) {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${location.host}/api/devices/${deviceSn}/screencast`
}

export { api }
export default api
