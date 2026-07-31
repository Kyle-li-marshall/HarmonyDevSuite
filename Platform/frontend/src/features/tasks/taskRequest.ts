import type { CreateTaskPayload } from '../../api'
import type {
  AgentStatus,
  CodingAgentType,
  PromptPreviewItem,
  Scenario,
  TaskExecution,
} from '../../types'


export type ReportLanguage = 'zh' | 'en'

export function reportLanguageForLocale(locale: string): ReportLanguage {
  return locale.trim().toLowerCase().startsWith('en') ? 'en' : 'zh'
}

export function withReportLanguage(
  payload: Omit<CreateTaskPayload, 'report_language'>,
  locale: string,
): CreateTaskPayload {
  return {
    ...payload,
    report_language: reportLanguageForLocale(locale),
  }
}

export function assertTaskAgentSelection(
  requestedAgent: CodingAgentType,
  task: Pick<TaskExecution, 'coding_agent_type'>,
): void {
  if (task.coding_agent_type !== requestedAgent) {
    throw new Error(
      `任务执行器不一致：选择了 ${requestedAgent}，后端返回 ${task.coding_agent_type}`,
    )
  }
}

export interface StaticPromptPreview {
  items: PromptPreviewItem[]
  agentAvailable: boolean
  agentPath: string | null
}

export function buildStaticPromptPreview(
  scenario: Scenario | null | undefined,
  selectedAgent: CodingAgentType,
  statuses: readonly AgentStatus[],
  workflowInputValues?: Record<string, unknown>,
): StaticPromptPreview {
  const status = statuses.find(item => item.agent_type === selectedAgent)
  return {
    items: (scenario?.pipeline.nodes ?? []).map(node => {
      const skillRef = node.agent?.skill || node.skill || null
      let skill = skillRef
      if (skillRef) {
        const match = skillRef.match(/^\$\{workflow\.inputs\.([^}]+)\}$/)
        if (match) {
          skill = String(workflowInputValues?.[match[1]] ?? skillRef)
        }
      }
      return {
        node_id: node.id,
        node_name: node.name,
        skill,
        subagent_type: null,
        prompt: node.prompt || '',
      }
    }),
    agentAvailable: status?.ready ?? false,
    agentPath: status?.path ?? null,
  }
}
