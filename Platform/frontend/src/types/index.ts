export interface Scenario {
  id: string
  name: string
  icon: string
  color: string
  description: string
  category: string
  pipeline: Pipeline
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
  status: NodeStatus
  started_at: string | null
  ended_at: string | null
  duration_seconds: number | null
  is_loop_node?: boolean
  current_round?: number
  error_message?: string | null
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
  created_at: string
  started_at: string | null
  ended_at: string | null
}

export type TaskStatus = 'created' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled'

export interface TaskSummary {
  id: string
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
  status?: string
  line?: string
  round?: number
  max_rounds?: number
  duration_seconds?: number
  nodes?: WsNodeInit[]
}

export interface WsNodeInit {
  id: string
  name: string
  status: NodeStatus
  is_loop: boolean
  current_round: number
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