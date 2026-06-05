import axios from 'axios'
import { Toast } from '@/ui'
import type { TaskRequest, TaskStatus, AppConfig, TaskLog, LocalConfig, BatchPlanRequest, BatchPlan, BatchPlanDetail, BatchCaseResult, CaseAnnotation, PlanResource, PlanResourceDetail, CreatePlanResourceRequest, CaseItem, CreateCaseRequest, AIParsedCase, ReportData, CaseExecutionHistory, PlanResourceUpdateRequest, ErrorAggregation, AnalyticsTrends, AnalyticsOverview, DeviceListResponse, AnalysisResult, PaginatedResponse, ComparisonGroupRequest, ComparisonGroup, AnalysisPrompt, ApiRecordSummary, ApiRecordDetail, ApiRecordListResponse } from '@/types'

const api = axios.create({ baseURL: '/api', timeout: 30000 })

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      Toast.error('未授权访问')
    } else if (error.response?.data?.detail) {
      Toast.error(error.response.data.detail)
    } else if (!error.config?.__silent) {
      Toast.error('请求失败')
    }
    return Promise.reject(error)
  }
)

export async function createTask(request: TaskRequest): Promise<TaskStatus> {
  const res = await api.post<TaskStatus>('/tasks', request)
  return res.data
}

export async function listTasks(): Promise<TaskStatus[]> {
  const res = await api.get<TaskStatus[]>('/tasks')
  return res.data
}

export interface ListTasksParams {
  page: number
  page_size: number
  status?: string
  search?: string
  task_type?: string
}

export async function listTasksPaginated(params: ListTasksParams): Promise<PaginatedResponse<TaskStatus>> {
  const res = await api.get<PaginatedResponse<TaskStatus>>('/tasks', { params })
  return res.data
}

export async function getTask(taskId: string): Promise<TaskStatus> {
  const res = await api.get<TaskStatus>(`/tasks/${taskId}`)
  return res.data
}

export async function deleteTask(taskId: string): Promise<void> {
  await api.delete(`/tasks/${taskId}`)
}

export async function cancelTask(taskId: string): Promise<{ message: string; task_id: string }> {
  const res = await api.post<{ message: string; task_id: string }>(`/tasks/${taskId}/cancel`)
  return res.data
}

export async function resumeTask(taskId: string, startIndex?: number): Promise<{ message: string; task_id: string; start_index: number; total_cases: number }> {
  const params = startIndex !== undefined ? { start_index: startIndex } : {}
  const res = await api.post<{ message: string; task_id: string; start_index: number; total_cases: number }>(`/tasks/${taskId}/resume`, null, { params })
  return res.data
}

export async function batchDeleteTasks(taskIds: string[]): Promise<{ deleted: string[] }> {
  const res = await api.delete<{ deleted: string[] }>('/tasks/batch', { data: { task_ids: taskIds } })
  return res.data
}

export async function getTaskLog(taskId: string): Promise<string> {
  const res = await api.get<TaskLog>(`/tasks/${taskId}/log`)
  return res.data.log
}

export async function getConfig(): Promise<AppConfig> {
  const res = await api.get<AppConfig>('/config')
  return res.data
}

export async function getLocalConfig(): Promise<LocalConfig> {
  const res = await api.get<LocalConfig>('/config/local')
  return res.data
}

export async function updateLocalConfig(data: LocalConfig): Promise<AppConfig> {
  const res = await api.put<AppConfig>('/config/local', data)
  return res.data
}

export function getReportUrl(taskId: string): string {
  return `/api/tasks/${taskId}/report`
}

export async function getTaskReportData(taskId: string): Promise<ReportData | null> {
  const res = await api.get<ReportData | null>(`/tasks/${taskId}/report-data`)
  return res.data
}

export function getScreenshotUrl(taskId: string, screenshotPath: string): string {
  const filename = screenshotPath.replace(/[/\\]/g, '/').split('/').pop()!
  return `/api/tasks/${taskId}/report/screenPath/${filename}`
}

export async function createBatchPlan(request: BatchPlanRequest): Promise<BatchPlan> {
  const res = await api.post<BatchPlan>('/batch/plans', request)
  return res.data
}

export async function executeBatchPlan(request: BatchPlanRequest): Promise<TaskStatus> {
  const res = await api.post<TaskStatus>('/batch/execute', request)
  return res.data
}

export async function listBatchPlans(): Promise<BatchPlan[]> {
  const res = await api.get<BatchPlan[]>('/batch/plans')
  return res.data
}

export async function listBatchPlansPaginated(page: number, pageSize: number): Promise<PaginatedResponse<BatchPlan>> {
  const res = await api.get<PaginatedResponse<BatchPlan>>('/batch/plans', { params: { page, page_size: pageSize } })
  return res.data
}

export async function getBatchPlan(planId: string): Promise<BatchPlanDetail> {
  const res = await api.get<BatchPlanDetail>(`/batch/plans/${planId}`)
  return res.data
}

export async function getBatchPlanLog(planId: string): Promise<string> {
  const res = await api.get<TaskLog>(`/batch/plans/${planId}/log`)
  return res.data.log
}

export async function getBatchPlanCases(planId: string): Promise<BatchCaseResult[]> {
  const res = await api.get<BatchCaseResult[]>(`/batch/plans/${planId}/cases`)
  return res.data
}

export async function getTaskCases(taskId: string): Promise<BatchCaseResult[]> {
  const res = await api.get<BatchCaseResult[]>(`/tasks/${taskId}/cases`)
  return res.data
}

export async function getTaskCaseLog(taskId: string, execIndex: number): Promise<string> {
  const res = await api.get<TaskLog>(`/tasks/${taskId}/cases/${execIndex}/log`)
  return res.data.log
}

export async function getTaskCaseReportData(taskId: string, execIndex: number): Promise<ReportData | null> {
  const res = await api.get<ReportData | null>(`/tasks/${taskId}/cases/${execIndex}/report-data`)
  return res.data
}

export function getTaskCaseScreenshotUrl(taskId: string, execIndex: number, screenshotPath: string): string {
  const filename = screenshotPath.replace(/[/\\]/g, '/').split('/').pop()!
  return `/api/tasks/${taskId}/cases/${execIndex}/report/screenPath/${filename}`
}

export function getTaskCaseReportUrl(taskId: string, execIndex: number): string {
  return `/api/tasks/${taskId}/cases/${execIndex}/report`
}

export async function getBatchPlanCaseLog(planId: string, execIndex: number): Promise<string> {
  const res = await api.get<TaskLog>(`/batch/plans/${planId}/cases/${execIndex}/log`)
  return res.data.log
}

export async function getBatchPlanCaseReportData(planId: string, execIndex: number): Promise<ReportData | null> {
  const res = await api.get<ReportData | null>(`/batch/plans/${planId}/cases/${execIndex}/report-data`)
  return res.data
}

export async function annotateCase(caseUuid: string, annotation: CaseAnnotation): Promise<CaseAnnotation> {
  const res = await api.put<CaseAnnotation>(`/cases/${caseUuid}/annotation`, annotation)
  return res.data
}

export async function getCaseAnnotation(caseUuid: string): Promise<CaseAnnotation | null> {
  const res = await api.get<CaseAnnotation | Record<string, never>>(`/cases/${caseUuid}/annotation`)
  return Object.keys(res.data).length > 0 ? res.data as CaseAnnotation : null
}

export function getBatchCaseScreenshotUrl(planId: string, execIndex: number, screenshotPath: string): string {
  const filename = screenshotPath.replace(/[/\\]/g, '/').split('/').pop()!
  return `/api/batch/plans/${planId}/cases/${execIndex}/report/screenPath/${filename}`
}

export function getBatchCaseReportUrl(planId: string, execIndex: number): string {
  return `/api/batch/plans/${planId}/cases/${execIndex}/report`
}

export async function openTaskDir(taskId: string): Promise<void> {
  await api.post(`/tasks/${taskId}/open-dir`)
}

export async function openBatchCaseDir(taskId: string, execIndex: number): Promise<void> {
  await api.post(`/tasks/${taskId}/cases/${execIndex}/open-dir`)
}

export async function deleteBatchPlan(planId: string): Promise<void> {
  await api.delete(`/batch/plans/${planId}`)
}

export async function batchDeleteBatchPlans(planIds: string[]): Promise<{ deleted: string[] }> {
  const res = await api.delete<{ deleted: string[] }>('/batch/plans/batch', { data: { plan_ids: planIds } })
  return res.data
}

export function getBatchReportUrl(planId: string): string {
  return `/api/batch/plans/${planId}/report`
}

export async function listPlanResources(): Promise<PlanResource[]> {
  const res = await api.get<PlanResource[]>('/plans/resources')
  return res.data
}

export async function listPlanResourcesPaginated(page: number, pageSize: number): Promise<PaginatedResponse<PlanResource>> {
  const res = await api.get<PaginatedResponse<PlanResource>>('/plans/resources', { params: { page, page_size: pageSize } })
  return res.data
}

export async function getPlanResource(filename: string): Promise<PlanResourceDetail> {
  const res = await api.get<PlanResourceDetail>(`/plans/resources/${filename}`)
  return res.data
}

export async function createPlanResource(request: CreatePlanResourceRequest): Promise<PlanResource> {
  const res = await api.post<PlanResource>('/plans/resources', request)
  return res.data
}

export async function deletePlanResource(filename: string): Promise<void> {
  await api.delete(`/plans/resources/${filename}`)
}

export async function listCases(params?: { domain?: string; app_name?: string; bundle_name?: string }): Promise<CaseItem[]> {
  const res = await api.get<CaseItem[]>('/cases', { params })
  return res.data
}

export async function listCasesPaginated(params: {
  page: number
  page_size: number
  domain?: string
  app_name?: string
  bundle_name?: string
  sort_by?: 'pass_rate' | 'total_runs' | 'avg_duration'
  sort_order?: 'asc' | 'desc'
}): Promise<PaginatedResponse<CaseItem>> {
  const res = await api.get<PaginatedResponse<CaseItem>>('/cases', { params })
  return res.data
}

export async function createCase(request: CreateCaseRequest): Promise<CaseItem> {
  const res = await api.post<CaseItem>('/cases', request)
  return res.data
}

export async function updateCase(request: CreateCaseRequest & { _source: string; _index: number }): Promise<CaseItem> {
  const res = await api.put<CaseItem>('/cases', request)
  return res.data
}

export async function listDomains(): Promise<string[]> {
  const res = await api.get<string[]>('/cases/domains')
  return res.data
}

export async function listApps(): Promise<string[]> {
  const res = await api.get<string[]>('/cases/apps')
  return res.data
}

export async function batchDeleteCases(items: { _source: string; _index: number }[]): Promise<{ deleted: { _source: string; _index: number }[] }> {
  const res = await api.delete<{ deleted: { _source: string; _index: number }[] }>('/cases/batch', { data: { items } })
  return res.data
}

export async function checkBatchCaseDebugSession(taskId: string, execIndex: number): Promise<{ has_session: boolean; active: boolean }> {
  const res = await api.get(`/tasks/${taskId}/cases/${execIndex}/debug/session`)
  return res.data
}

export async function startBatchCaseDebugSession(taskId: string, execIndex: number): Promise<{ status: string }> {
  const res = await api.post(`/tasks/${taskId}/cases/${execIndex}/debug/start`)
  return res.data
}

export async function getBatchCaseDebugHistory(taskId: string, execIndex: number): Promise<{ history: { role: string; content: string }[] }> {
  const res = await api.get(`/tasks/${taskId}/cases/${execIndex}/debug/history`)
  return res.data
}

export async function stopBatchCaseDebugSession(taskId: string, execIndex: number): Promise<{ status: string }> {
  const res = await api.post(`/tasks/${taskId}/cases/${execIndex}/debug/stop`)
  return res.data
}

export function getBatchCaseDebugChatUrl(taskId: string, execIndex: number): string {
  return `/api/tasks/${taskId}/cases/${execIndex}/debug/chat`
}

export async function getCasesExecutionHistory(): Promise<Record<string, CaseExecutionHistory>> {
  const res = await api.get<Record<string, CaseExecutionHistory>>('/cases/history')
  return res.data
}

export async function getCasesExecutionStatus(): Promise<Record<string, CaseExecutionHistory>> {
  const res = await api.get<Record<string, CaseExecutionHistory>>('/cases/execution-status')
  return res.data
}

export async function getPlanExecutionStatus(planId: string): Promise<{
  plan_id: string
  total_runs: number
  pass_count: number
  fail_count: number
  pass_rate: number
  avg_duration: number
  max_duration: number
  min_duration: number
  last_run: any
}> {
  const res = await api.get(`/plans/${planId}/execution-status`)
  return res.data
}

export async function updatePlanResource(filename: string, request: PlanResourceUpdateRequest): Promise<PlanResource> {
  const res = await api.put<PlanResource>(`/plans/resources/${filename}`, request)
  return res.data
}

export async function getErrorAggregation(): Promise<ErrorAggregation> {
  const res = await api.get<ErrorAggregation>('/analytics/errors')
  return res.data
}

export async function getAnalyticsTrends(days?: number): Promise<AnalyticsTrends> {
  const res = await api.get<AnalyticsTrends>('/analytics/trends', { params: { days: days || 30 } })
  return res.data
}

export async function getAnalyticsOverview(): Promise<AnalyticsOverview> {
  const res = await api.get<AnalyticsOverview>('/analytics/overview')
  return res.data
}

export async function listDevices(): Promise<DeviceListResponse> {
  const res = await api.get<DeviceListResponse>('/devices')
  return res.data
}

export async function selectDevice(deviceSn: string): Promise<{ message: string; device_sn: string }> {
  const res = await api.post(`/devices/${deviceSn}/select`)
  return res.data
}

export async function aiParseCases(content: string): Promise<{ cases: AIParsedCase[] }> {
  const res = await api.post<{ cases: AIParsedCase[] }>('/cases/ai-parse', { content }, { timeout: 300000 })
  return res.data
}

// SSE 流式请求，需要 ReadableStream，保留 fetch
export async function analyzeCase(reportData: ReportData, reportDir: string = '', signal?: AbortSignal): Promise<Response> {
  return fetch('/api/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ report_data: reportData, report_dir: reportDir }),
    signal,
  })
}

// SSE 流式请求，需要 ReadableStream，保留 fetch
export async function analyzeTask(taskId: string, signal?: AbortSignal): Promise<Response> {
  return fetch('/api/analyze-task', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ task_id: taskId }),
    signal,
  })
}

export function debugLog(message: string, data?: any) {
  const log = {
    timestamp: new Date().toISOString(),
    message,
    data: data ? JSON.stringify(data).slice(0, 500) : null
  }
  api.post('/debug-logs', log, { __silent: true } as any).catch(() => {})
}

export async function createComparisonGroup(request: ComparisonGroupRequest): Promise<ComparisonGroup> {
  const res = await api.post<ComparisonGroup>('/comparison-groups', request)
  return res.data
}

export async function listComparisonGroups(): Promise<ComparisonGroup[]> {
  const res = await api.get<ComparisonGroup[]>('/comparison-groups')
  return res.data
}

export async function getComparisonGroup(groupId: string): Promise<{ group: ComparisonGroup; status: any }> {
  const res = await api.get<{ group: ComparisonGroup; status: any }>(`/comparison-groups/${groupId}`)
  return res.data
}

export async function getComparisonReport(groupId: string): Promise<any> {
  const res = await api.get(`/comparison-groups/${groupId}/report`)
  return res.data
}

export async function deleteComparisonGroup(groupId: string, cascade: boolean = true): Promise<{ group_id: string; deleted_tasks: string[] }> {
  const res = await api.delete<{ group_id: string; deleted_tasks: string[] }>(`/comparison-groups/${groupId}`, { params: { cascade } })
  return res.data
}

export async function getPromptVersions(): Promise<string[]> {
  const res = await api.get<{ versions: string[] }>('/prompts/versions')
  return res.data.versions
}

// ===== 执行提示词管理 =====

export async function getExecPromptContent(version: string): Promise<{ version: string; content: string; file_size: number; modified_at: number }> {
  const res = await api.get(`/exec-prompts/${version}`)
  return res.data
}

export async function updateExecPromptContent(version: string, content: string): Promise<{ version: string; message: string }> {
  const res = await api.put(`/exec-prompts/${version}`, { content })
  return res.data
}

export async function getActiveExecPromptVersion(): Promise<{ active_version: string; available_versions: string[] }> {
  const res = await api.get('/exec-prompts/active')
  return res.data
}

export async function setActiveExecPromptVersion(version: string): Promise<{ active_version: string; message: string }> {
  const res = await api.put('/exec-prompts/active', { version })
  return res.data
}

export interface SessionHistoryMessage {
  role: string
  content?: string
  name?: string
  arguments?: Record<string, unknown>
}

// TASK-3 (RC-5 修复): 添加分页参数支持，默认 limit=50
export async function getTaskSessionHistory(
  taskId: string,
  execIndex?: number,
  limit: number = 50,
  offset: number = 0,
): Promise<{ history: SessionHistoryMessage[] }> {
  const params: Record<string, string | number> = { limit, offset }
  if (execIndex != null) params.exec_index = execIndex
  const res = await api.get<{ history: SessionHistoryMessage[] }>(`/debug/session/task/${taskId}/history`, { params })
  return res.data
}

// TASK-3: 添加分页参数支持
export async function readSessionFile(
  dbPath: string,
  limit: number = 50,
  offset: number = 0,
): Promise<{ history: SessionHistoryMessage[] }> {
  const res = await api.post<{ history: SessionHistoryMessage[] }>('/debug/session/read-history', {
    db_path: dbPath,
    limit,
    offset,
  })
  return res.data
}

export async function listAnalysisPrompts(category?: 'case' | 'task'): Promise<AnalysisPrompt[]> {
  const res = await api.get<AnalysisPrompt[]>('/analysis-prompts', { params: category ? { category } : {} })
  return res.data
}

export async function getAnalysisPrompt(id: string): Promise<AnalysisPrompt> {
  const res = await api.get<AnalysisPrompt>(`/analysis-prompts/${id}`)
  return res.data
}

export async function createAnalysisPrompt(data: { name: string; category: 'case' | 'task'; content: string; is_default?: boolean }): Promise<AnalysisPrompt> {
  const res = await api.post<AnalysisPrompt>('/analysis-prompts', data)
  return res.data
}

export async function updateAnalysisPrompt(id: string, data: { name?: string; category?: 'case' | 'task'; content?: string; is_default?: boolean }): Promise<AnalysisPrompt> {
  const res = await api.put<AnalysisPrompt>(`/analysis-prompts/${id}`, data)
  return res.data
}

export async function deleteAnalysisPrompt(id: string): Promise<void> {
  await api.delete(`/analysis-prompts/${id}`)
}

export async function setAnalysisPromptDefault(id: string): Promise<AnalysisPrompt> {
  const res = await api.put<AnalysisPrompt>(`/analysis-prompts/${id}/set-default`)
  return res.data
}

// ===== API 录制记录 =====

export async function getApiRecords(
  taskId: string,
  execIndex: number,
  params?: { page?: number; page_size?: number; step_number?: number }
): Promise<ApiRecordListResponse> {
  const res = await api.get<ApiRecordListResponse>(`/tasks/${taskId}/cases/${execIndex}/api-records`, { params })
  return res.data
}

export async function getApiRecordDetail(
  taskId: string,
  execIndex: number,
  recordId: number
): Promise<ApiRecordDetail> {
  const res = await api.get<ApiRecordDetail>(`/tasks/${taskId}/cases/${execIndex}/api-records/${recordId}`)
  return res.data
}