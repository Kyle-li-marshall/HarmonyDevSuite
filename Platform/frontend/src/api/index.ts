import axios from 'axios'
import type { Scenario, TaskExecution, TaskSummary, CustomNodeTemplate } from '../types'

const api = axios.create({ baseURL: '/api' })

export const getScenarios = () => api.get<Scenario[]>('/scenarios')
export const getScenario = (id: string) => api.get<Scenario>(`/scenarios/${id}`)
export const createTask = (data: {
  scenario_id: string
  android_project_path: string
  target_project_path: string
  assets_output_path?: string
  max_rounds_review?: number
  max_rounds_test?: number
  skip_test?: boolean
}) => api.post<TaskExecution>('/tasks', data)
export const createCustomTask = (data: {
  android_project_path: string
  target_project_path: string
  assets_output_path?: string
  nodes: CustomNodeTemplate[]
}) => api.post<TaskExecution>('/tasks/custom', data)
export const getTasks = () => api.get<TaskSummary[]>('/tasks')
export const getTask = (id: string) => api.get<TaskExecution>(`/tasks/${id}`)
export const startTask = (id: string) => api.post(`/tasks/${id}/start`)
export const cancelTask = (id: string) => api.post(`/tasks/${id}/cancel`)
export const getStdout = (taskId: string, nodeId: string) => api.get(`/tasks/${taskId}/stdout/${nodeId}`)

export function createStdoutSSEUrl(taskId: string, nodeId: string) {
  return `/api/tasks/${taskId}/stream/${nodeId}`
}

export default api