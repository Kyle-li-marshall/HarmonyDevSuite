<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/core'
import jsonLang from 'highlight.js/lib/languages/json'
import kotlinLang from 'highlight.js/lib/languages/kotlin'
import xmlLang from 'highlight.js/lib/languages/xml'
import bashLang from 'highlight.js/lib/languages/bash'
import markdownLang from 'highlight.js/lib/languages/markdown'
import 'highlight.js/styles/github.css'
import { cancelTask, resumeTaskFromFailed, killTaskProcess, getTaskProcesses, createArtifactUrl, getSkills, getSkillFiles, readSkillFile, getSubAgentFiles, readSubAgentFile } from '../api'
import { usePipelineStream } from '../composables/usePipelineStream'
import { useTaskLifecycle } from '../composables/useTaskLifecycle'
import { useNodeOutputs } from '../composables/useNodeOutputs'
import { useDeclarativeTestReport } from '../composables/useDeclarativeTestReport'
import { useTaskLogs } from '../composables/useTaskLogs'
import { useNodeEvents } from '../composables/useNodeEvents'
import type { NodeProcessEvent } from '../composables/useNodeEvents'
import { useNodeTrace } from '../composables/useNodeTrace'
import {
  subagentSessionsFingerprint,
  useSubagentConversation,
} from '../composables/useSubagentConversation'
import type { TaskExecution, NodeStatus, PipelineNode } from '../types'
import PipelineFlow from '../components/PipelineFlow.vue'
import StdoutTerminal from '../components/StdoutTerminal.vue'
import ProcessMonitorPanel from '../components/ProcessMonitorPanel.vue'
import TestIntentsDialog from '../components/TestIntentsDialog.vue'
import TestExecutionDialog from '../components/TestExecutionDialog.vue'
import TestReportDialog from '../components/TestReportDialog.vue'
import DeviceScreencastPanel from '../components/DeviceScreencastPanel.vue'
import TaskHeaderActions from '../components/TaskHeaderActions.vue'
import TaskWorkspace from '../components/TaskWorkspace.vue'
import type { TaskWorkspaceTab } from '../components/TaskWorkspace.vue'
import { migrationArtifactFamily } from '../features/tasks/artifactPresentation'
import { isDeclarativeWorkflow } from '../features/tasks/pipelineTopology'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import { ArrowDown, ArrowUp } from '@element-plus/icons-vue'

const NodeOutputBrowser = defineAsyncComponent(
  () => import('../components/NodeOutputBrowser.vue'),
)
const NodeGatePanel = defineAsyncComponent(
  () => import('../components/NodeGatePanel.vue'),
)
const IntelligentAttributionPanel = defineAsyncComponent(
  () => import('../components/IntelligentAttributionPanel.vue'),
)

const { t, te } = useI18n()
const route = useRoute()
const router = useRouter()
const taskIdRef = computed(() => route.params.taskId as string)
const activeNodeId = ref<string | null>(null)
const autoScroll = ref(true)
const activeBottomTab = ref<TaskWorkspaceTab>('log')

function scenarioNameByObj(s: any): string {
  if (!s) return ''
  if (s.scenario_id) return t(`scenarioData.${s.scenario_id}.name`, s.scenario_name || '')
  return s.scenario_name || s.id || ''
}

function nodeName(node: any): string {
  if (node?.name) return node.name
  if (!node?.id) return ''
  const key = `nodeData.${node.id}.name`
  if (te(key)) return t(key)
  return node.id
}

const { messages, stdoutLines, nodeStatuses, nodeDurations, remediationStates, connected, taskStatus, processes, directExecutionReady, connect, disconnect } = usePipelineStream(taskIdRef as any)
const {
  task,
  liveStatus,
  loadTask,
  refreshTask,
  startPolling,
  stopPolling,
} = useTaskLifecycle(taskIdRef, {
  connected,
  streamStatus: taskStatus,
})
const {
  artifactsByNode,
  loading: artifactsLoading,
  selectedArtifactPath,
  activeArtifacts,
  refreshOutputs: refreshArtifacts,
} = useNodeOutputs(task, activeNodeId)
const {
  hasReport: hasDeclarativeTestReport,
  openReport: openDeclarativeTestReport,
} = useDeclarativeTestReport({
  task,
  artifactsByNode,
  refreshArtifacts,
  activeNodeId,
  activeBottomTab,
  selectedArtifactPath,
})

const processExpanded = ref(false)
const {
  unreadLogCount,
  activeLogIsLive,
  getStdoutForNode,
  hydrateHistoricalLogs,
} = useTaskLogs({
  task,
  liveStatus,
  activeNodeId,
  nodeStatuses,
  stdoutLines,
  activeTab: activeBottomTab,
})
const {
  activeEvents,
  replayJsonLines: replayNodeEventLines,
} = useNodeEvents(messages, activeNodeId)
const {
  trace: activeTrace,
  loading: traceLoading,
  error: traceError,
  isLive: traceIsLive,
  reload: reloadTrace,
} = useNodeTrace(taskIdRef as any, activeNodeId, computed(() =>
  activeNodeId.value ? nodeStatuses.value[activeNodeId.value] : null,
))
const selectedTraceIdx = ref(0)
const selectedTraceId = ref<string | null>(null)
const collapsedRounds = ref<Set<number>>(new Set())
const selectedDiagnostics = ref<{ round: number; items: any[] } | null>(null)
const diagFilter = ref<'error' | 'warn' | 'all'>('error')
const expandedDiags = ref<Set<number>>(new Set())

const filteredDiagnostics = computed(() => {
  if (!selectedDiagnostics.value) return []
  const items = selectedDiagnostics.value.items
  if (diagFilter.value === 'all') return items
  return items.filter(d => d.level === diagFilter.value)
})

function toggleDiagExpand(idx: number) {
  const next = new Set(expandedDiags.value)
  if (next.has(idx)) next.delete(idx)
  else next.add(idx)
  expandedDiags.value = next
}

function copyDiagMessage(text: string) {
  navigator.clipboard.writeText(text)
  ElMessage.success('已复制')
}

const collapsedReasonings = ref<Set<string>>(new Set())
const collapsedParts = ref<Set<string>>(new Set())
const collapsedSubs = ref<Set<string>>(new Set())

function toggleReasoningExpand(pi: number) {
  const key = `${pi}`
  const next = new Set(collapsedReasonings.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  collapsedReasonings.value = next
}

function togglePartExpand(pi: number) {
  const key = `${pi}`
  const next = new Set(collapsedParts.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  collapsedParts.value = next
}

function toggleSubExpand(pi: number, field: string) {
  const key = `${pi}-${field}`
  const next = new Set(collapsedSubs.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  collapsedSubs.value = next
}

const selectedTraceMsg = computed(() =>
  activeTrace.value?.messages[selectedTraceIdx.value] ?? null,
)

// Build the visible list: hide messages inside collapsed rounds
const visibleTraceMessages = computed(() => {
  if (!activeTrace.value) return []
  const msgs = activeTrace.value.messages
  const result: { msg: typeof msgs[0]; originalIndex: number }[] = []
  let currentRound: number | null = null
  for (let i = 0; i < msgs.length; i++) {
    const msg = msgs[i]
    if (msg.role === 'round-separator') {
      currentRound = msg.round ?? null
      result.push({ msg, originalIndex: i })
    } else if (currentRound !== null && collapsedRounds.value.has(currentRound)) {
      // skip — round is collapsed
    } else {
      result.push({ msg, originalIndex: i })
    }
  }
  return result
})

watch(() => activeTrace.value, () => {
  // Preserve selected message by ID across refreshes
  if (selectedTraceId.value && activeTrace.value) {
    const idx = activeTrace.value.messages.findIndex(
      m => m.id === selectedTraceId.value,
    )
    if (idx >= 0) {
      selectedTraceIdx.value = idx
    } else {
      selectedTraceIdx.value = 0
      selectedTraceId.value = activeTrace.value.messages[0]?.id ?? null
    }
  } else {
    selectedTraceIdx.value = 0
    selectedTraceId.value = activeTrace.value?.messages[0]?.id ?? null
  }
})

function selectTraceByOriginalIdx(originalIdx: number) {
  selectedTraceIdx.value = originalIdx
  const msg = activeTrace.value?.messages[originalIdx]
  selectedTraceId.value = msg?.id ?? null
}

function toggleRound(round: number) {
  const next = new Set(collapsedRounds.value)
  if (next.has(round)) next.delete(round)
  else next.add(round)
  collapsedRounds.value = next
}

function isRoundCollapsed(round: number) {
  return collapsedRounds.value.has(round)
}

function traceSummary(msg: { parts: Array<{ type: string; text?: string; tool?: string; title?: string }> }): string {
  const first = msg.parts.find(p => p.type === 'text')
  if (first?.text) return first.text.slice(0, 120)
  const tool = msg.parts.find(p => p.type === 'tool')
  if (tool) return tool.title || tool.tool || ''
  const reasoning = msg.parts.find(p => p.type === 'reasoning')
  if (reasoning?.text) return reasoning.text.slice(0, 120)
  return ''
}

function tracePartType(msg: { parts: Array<{ type: string }> }): string {
  return msg.parts[0]?.type || 'unknown'
}

function tracePartStatus(msg: { parts: Array<{ type: string; status?: string }> }): string | undefined {
  return msg.parts[0]?.status
}

function tracePartLabel(msg: { parts: Array<{ type: string; tool?: string }> }): string {
  const p = msg.parts[0]
  if (!p) return ''
  if (p.type === 'tool') return p.tool || 'tool'
  if (p.type === 'text') return 'text'
  if (p.type === 'reasoning') return 'reasoning'
  return p.type
}

function formatTraceTime(ts: string): string {
  try {
    const d = new Date(ts)
    return d.toLocaleTimeString('en-GB', { hour12: false })
  } catch {
    return ts
  }
}

function traceBorderClass(role: string): string {
  switch (role) {
    case 'system': return 'border-white/10'
    case 'user': return 'border-blue-400/30'
    case 'tool': return 'border-white/15'
    default: return 'border-emerald-400/30'
  }
}

const activePermissionRequest = computed(() => (
  [...activeEvents.value]
    .reverse()
    .find(event => event.type === 'permission_required') ?? null
))
const sidebarCollapsed = ref(false)
const hasRunningProcess = computed(() => processes.value.some(p => p.status === 'running'))
const canResumeFromFailed = computed(() => {
  if (liveStatus.value !== 'failed' && liveStatus.value !== 'cancelled' && liveStatus.value !== 'interrupted') return false
  const resumable = new Set(['failed', 'pending', 'in_progress', 'cancelled'])
  return !!task.value?.pipeline.nodes.some(node => resumable.has(node.status))
})
interface SkillFile {
  path: string
  name: string
  size: number
  is_editable: boolean
}

interface SkillItem {
  name: string
  description: string
  has_skill_md: boolean
  has_workflow: boolean
  has_roles: boolean
}

interface SkillCategory {
  name: string
  skills: SkillItem[]
  skill_count: number
}

interface SkillTreeNode {
  name: string
  path: string
  type: 'directory' | 'file'
  file?: SkillFile
  children: SkillTreeNode[]
}

const skillCategories = ref<Record<string, SkillCategory>>({})
const skillFiles = ref<SkillFile[]>([])
const skillLoading = ref(false)
const skillError = ref('')
const activeSkillCategory = ref('')
const activeSkillFile = ref('')
const activeSkillContent = ref('')
const expandedSkillDirs = ref<Set<string>>(new Set(['']))
const activeResourceKind = ref<'skill' | 'subagent' | null>(null)
const activeResourcePreviewKind = ref<'markdown' | 'code' | 'text'>('text')

hljs.registerLanguage('json', jsonLang)
hljs.registerLanguage('kotlin', kotlinLang)
hljs.registerLanguage('xml', xmlLang)
hljs.registerLanguage('bash', bashLang)
hljs.registerLanguage('markdown', markdownLang)

const markdownRenderer = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  typographer: false,
  highlight(code, lang) {
    const language = lang && hljs.getLanguage(lang) ? lang : ''
    if (language) return hljs.highlight(code, { language }).value
    return hljs.highlightAuto(code).value
  },
})

const showIntentsDialog = ref(false)
const showExecutionDialog = ref(false)
const showReportDialog = ref(false)
const flowCollapsed = ref(false)

const hasTestDesignNode = computed(() => task.value?.pipeline.nodes.some(node => node.id === 'test-design' || node.id === 'intent-generation') || false)
const hasTestExecutionNode = computed(() => task.value?.pipeline.nodes.some(
  node => node.id === 'test-execution' || node.id === 'case-exec',
) || false)
const hasLegacyTestExecutionAction = computed(() => (
  hasTestExecutionNode.value
  && !isDeclarativeWorkflow(task.value?.pipeline.nodes || [])
))
const hasScenarioTestControls = computed(() => task.value?.scenario_id === 'intent-test' || hasTestDesignNode.value || hasTestExecutionNode.value)
const isTestDesignScenario = computed(() => task.value?.scenario_id === 'e2e-test-design')
const isFidelityScenario = computed(() => task.value?.scenario_id === 'eval-ui-fidelity')
const isFigmaToArkUIScenario = computed(() => task.value?.scenario_id === 'd2c-figma-to-arkui')
const isDfxScenario = computed(() => ['dfx-jscrash', 'dfx-arkts-oom', 'dfx-arkts-oom-source', 'dfx-native-oom', 'dfx-cppcrash', 'dfx-appfreeze'].includes(task.value?.scenario_id || ''))
const artifactFamily = computed(() => migrationArtifactFamily(task.value?.scenario_id))
const executionFlowHeight = computed(() => {
  const nodes = task.value?.pipeline.nodes || []
  if (nodes.some(node => node.remediation)) return 'clamp(260px, 28vh, 340px)'
  if (nodes.length <= 2) return 'clamp(160px, 18vh, 210px)'
  if (nodes.some(node => node.depends_on?.length)) return 'clamp(230px, 25vh, 300px)'
  return 'clamp(190px, 22vh, 250px)'
})
const artifactFileTitle = computed(() => {
  if (isFigmaToArkUIScenario.value) {
    const nodeId = activeNodeId.value
    if (nodeId === 'figma-fetch') return t('pipelineRun.artifactTitleFigmaFetch')
    if (nodeId === 'react-preview') return t('pipelineRun.artifactTitleReactPreview')
    if (nodeId === 'ui-generate') return t('pipelineRun.artifactTitleArkUIGen')
    if (nodeId === 'build') return t('pipelineRun.artifactTitleArkUIBuild')
    if (nodeId === 'fidelity' || nodeId === 'fidelity-score') return t('pipelineRun.artifactTitleFidelityCompare')
    if (nodeId === 'layout-eval') return t('pipelineRun.artifactTitleLayoutEval')
    return t('pipelineRun.artifactTitleDefault')
  }
  if (isFidelityScenario.value) {
    if (activeNodeId.value === 'report') return t('pipelineRun.artifactTitleFidelityReport')
    return t('pipelineRun.artifactTitleFidelity')
  }
  if (isDfxScenario.value) return t('pipelineRun.artifactTitleDefault')
  if (artifactFamily.value === 'arkts') return t('pipelineRun.artifactTitleArkts')
  if (artifactFamily.value === 'kmp') return t('pipelineRun.artifactTitleKmp')
  if (!isTestDesignScenario.value) return t('pipelineRun.artifactTitleDefault')
  const nodeId = activeNodeId.value
  if (nodeId === 'feature-checklist-gen') return t('pipelineRun.artifactTitleChecklist')
  if (nodeId === 'testcase-gen') return t('pipelineRun.artifactTitleTestcase')
  return t('pipelineRun.artifactTitleDefault')
})
const artifactEmptyText = computed(() => {
  if (isFigmaToArkUIScenario.value) return t('pipelineRun.artifactEmptyFigma')
  if (isFidelityScenario.value) return t('pipelineRun.artifactEmptyFidelity')
  if (isDfxScenario.value) return t('pipelineRun.artifactEmptyDefault')
  if (isTestDesignScenario.value) return t('pipelineRun.artifactEmptyTest')
  if (artifactFamily.value === 'arkts') return t('pipelineRun.artifactEmptyArkts')
  if (artifactFamily.value === 'kmp') return t('pipelineRun.artifactEmptyKmp')
  return t('pipelineRun.artifactEmptyDefault')
})
const activeArtifactFileTitle = computed(() => (
  activeBottomTab.value === 'test-report'
    ? t('pipelineRun.testReport')
    : artifactFileTitle.value
))

watch(directExecutionReady, (ready) => {
  if (ready) {
    showExecutionDialog.value = true
    ElMessage.success(t('testExecution.pipelineReady'))
  }
})

const currentRunningNodeId = computed(() => {
  if (!task.value) return null
  for (const node of task.value.pipeline.nodes) {
    const status = nodeStatuses.value[node.id] || node.status
    if (status === 'in_progress') return node.id
  }
  return null
})

watch(currentRunningNodeId, (id) => {
  if (id) activeNodeId.value = id
})

watch(liveStatus, (newStatus) => {
  if (newStatus === 'completed' || newStatus === 'failed' || newStatus === 'cancelled') {
    refreshTask()
    refreshArtifacts()
  }
})

watch(nodeStatuses, (statuses) => {
  if (!task.value) return
  for (const node of task.value.pipeline.nodes) {
    if (statuses[node.id]) node.status = statuses[node.id] as NodeStatus
  }
}, { deep: true })

watch(processes, (newProcs) => {
  if (newProcs.some(p => p.status === 'running') && !processExpanded.value) {
    processExpanded.value = true
  }
}, { deep: true })

function selectNode(nodeId: string) { activeNodeId.value = nodeId }

function handleWorkspaceTabChange(tab: TaskWorkspaceTab) {
  if (tab === 'test-report') {
    void openDeclarativeTestReport()
    return
  }
  activeBottomTab.value = tab
}

function findNodeById(nodeId: string | null): PipelineNode | null {
  if (!nodeId || !task.value) return null
  for (const node of task.value.pipeline.nodes) {
    if (node.id === nodeId) return node
  }
  return null
}

const activePipelineNode = computed(() => findNodeById(activeNodeId.value))

const activeSkillName = computed(() => {
  const raw = activePipelineNode.value?.skill || ''
  if (!raw) return ''
  // Resolve ${workflow.inputs.<name>} references from workflow_inputs
  const match = raw.match(/^\$\{workflow\.inputs\.(\S+)\}$/)
  if (match) {
    const key = match[1]
    const resolved = (task.value?.workflow_inputs as Record<string, unknown>)?.[key]
    return typeof resolved === 'string' ? resolved : ''
  }
  return raw
})
const activeSubagentName = computed(() => activePipelineNode.value?.subagent_type || '')
const activeResourceName = computed(() => activeSkillName.value || activeSubagentName.value || '')

const codingAgentDisplayNames: Record<string, string> = {
  'opencode': 'OpenCode',
  'copilot': 'GitHub Copilot CLI',
  'dsh': 'DeepSeek Harness',
  'jiuwenswarm': 'JiuwenSwarm',
  'deveco-coder': 'DevEco Code',
  'claude': 'Claude',
}

const taskAgentName = computed(() => {
  const agentType = task.value?.coding_agent_type
  if (!agentType) return ''
  return codingAgentDisplayNames[agentType] || agentType
})

const activeAgentItems = computed(() => {
  const items: { label: string; value: string }[] = []
  if (task.value?.coding_agent_type) {
    items.push({
      label: 'Coding Agent',
      value: codingAgentDisplayNames[task.value.coding_agent_type] || task.value.coding_agent_type,
    })
  }
  if (activePipelineNode.value?.subagent_type) items.push({ label: 'SubAgent', value: activePipelineNode.value.subagent_type })
  return items
})

const activeSubagentEvents = computed(() => activeEvents.value.filter(
  event => event.phase === 'subagent' || event.type.startsWith('subagent_'),
))

const activeSubagentSessions = computed<NodeProcessEvent[]>(() => {
  const sessions = new Map<string, NodeProcessEvent>()
  activeSubagentEvents.value.forEach((event, index) => {
    const key = event.session_id || `${event.agent_name || 'subagent'}-${index}`
    sessions.set(key, { ...(sessions.get(key) || {}), ...event })
  })
  return [...sessions.values()]
})

const {
  selectedSessionId: selectedSubagentSessionId,
  selectedEvent: selectedSubagentEvent,
  selectedConversation: selectedSubagentConversation,
  loading: subagentConversationLoading,
  error: subagentConversationError,
  selectConversation: selectSubagent,
} = useSubagentConversation(
  activeNodeId,
  activeSubagentSessions,
  artifactUrl,
  { loadErrorMessage: t('pipelineRun.subagentConversationLoadFailed') },
)

function displayConversationValue(value: unknown): string {
  if (typeof value === 'string') return value
  return JSON.stringify(value, null, 2)
}

function traceFormatValue(value: unknown): string {
  if (typeof value === 'string') return value
  return JSON.stringify(value, null, 2)
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds.toFixed(1)}s`
  const m = Math.floor(seconds / 60)
  const s = Math.round(seconds % 60)
  return `${m}m${s}s`
}

function durationColorClass(seconds: number | null | undefined): string {
  if (seconds == null) return 'text-white/40'
  if (seconds >= 60) return 'text-red-400'
  if (seconds >= 30) return 'text-amber-400'
  return 'text-white/40'
}

function traceMessageClass(role: string): string {
  switch (role) {
    case 'system':
      return 'rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2'
    case 'user':
      return 'rounded-lg border-l-2 border-blue-400/40 bg-blue-400/[0.03] px-3 py-2'
    case 'tool':
      return 'rounded-lg border border-white/8 bg-black/20 px-3 py-2'
    default:
      return 'rounded-lg border-l-2 border-emerald-400/40 bg-emerald-400/[0.03] px-3 py-2'
  }
}

function traceRoleClass(role: string): string {
  switch (role) {
    case 'system':
      return 'font-mono text-white/40'
    case 'user':
      return 'font-mono text-blue-300/70'
    case 'tool':
      return 'font-mono text-white/50'
    default:
      return 'font-mono text-emerald-300/70'
  }
}

function traceToolMarker(status?: string): string {
  switch (status) {
    case 'completed':
    case 'success':
      return '✓'
    case 'failed':
    case 'error':
      return '✗'
    case 'running':
    case 'pending':
      return '→'
    default:
      return '•'
  }
}

function traceToolStatusClass(status?: string): string {
  switch (status) {
    case 'completed':
    case 'success':
      return 'text-emerald-400'
    case 'failed':
    case 'error':
      return 'text-red-400'
    default:
      return 'text-cyan-400'
  }
}

watch(
  [
    activeNodeId,
    activeBottomTab,
    () => subagentSessionsFingerprint(activeSubagentSessions.value),
  ],
  () => {
    if (activeBottomTab.value !== 'agent') return
    const current = activeSubagentSessions.value.find(
      event => event.session_id === selectedSubagentSessionId.value,
    )
    const target = current || activeSubagentSessions.value[0]
    if (target) void selectSubagent(target, true)
  },
)

const activeSkillHtml = computed(() => {
  if (!activeSkillContent.value) return ''
  if (activeResourcePreviewKind.value === 'markdown') return markdownRenderer.render(activeSkillContent.value)
  if (activeResourcePreviewKind.value === 'code') {
    const language = languageForFile(activeSkillFile.value)
    const highlighted = language && hljs.getLanguage(language)
      ? hljs.highlight(activeSkillContent.value, { language }).value
      : hljs.highlightAuto(activeSkillContent.value).value
    return highlighted
  }
  return ''
})

const skillTree = computed<SkillTreeNode[]>(() => {
  const root: SkillTreeNode = { name: activeResourceName.value, path: '', type: 'directory', children: [] }
  const directoryMap = new Map<string, SkillTreeNode>([['', root]])

  for (const file of skillFiles.value) {
    const parts = file.path.split('/').filter(Boolean)
    let current = root
    let currentPath = ''

    parts.forEach((part, index) => {
      const isFile = index === parts.length - 1
      currentPath = currentPath ? `${currentPath}/${part}` : part
      if (isFile) {
        current.children.push({ name: part, path: currentPath, type: 'file', file, children: [] })
      } else {
        let directory = directoryMap.get(currentPath)
        if (!directory) {
          directory = { name: part, path: currentPath, type: 'directory', children: [] }
          directoryMap.set(currentPath, directory)
          current.children.push(directory)
        }
        current = directory
      }
    })
  }

  function sortNodes(nodes: SkillTreeNode[]) {
    nodes.sort((a, b) => {
      if (a.type !== b.type) return a.type === 'directory' ? -1 : 1
      return a.name.localeCompare(b.name)
    })
    nodes.forEach(node => sortNodes(node.children))
  }

  sortNodes(root.children)
  return root.children
})

const visibleSkillTreeRows = computed(() => {
  const rows: Array<{ node: SkillTreeNode; depth: number }> = []
  function walk(nodes: SkillTreeNode[], depth: number) {
    for (const node of nodes) {
      rows.push({ node, depth })
      if (node.type === 'directory' && isSkillDirExpanded(node.path)) {
        walk(node.children, depth + 1)
      }
    }
  }
  walk(skillTree.value, 0)
  return rows
})

function findSkillCategory(skillName: string): string {
  for (const [categoryName, category] of Object.entries(skillCategories.value)) {
    if (category.skills.some(skill => skill.name === skillName)) return categoryName
  }
  return ''
}

function previewKindForFile(filePath: string): 'markdown' | 'code' | 'text' {
  const lower = filePath.toLowerCase()
  if (lower.endsWith('.md') || lower.endsWith('.markdown')) return 'markdown'
  if (/\.(kt|kts|java|xml|json|json5|yaml|yml|toml|py|js|ts|vue|css|html|sh|gradle|properties)$/.test(lower)) return 'code'
  return 'text'
}

function languageForFile(filePath: string): string {
  const lower = filePath.toLowerCase()
  if (lower.endsWith('.json') || lower.endsWith('.json5')) return 'json'
  if (lower.endsWith('.kt') || lower.endsWith('.kts') || lower.endsWith('.gradle')) return 'kotlin'
  if (lower.endsWith('.xml') || lower.endsWith('.html') || lower.endsWith('.vue')) return 'xml'
  if (lower.endsWith('.sh')) return 'bash'
  if (lower.endsWith('.md') || lower.endsWith('.markdown')) return 'markdown'
  return ''
}

async function ensureSkillCategories() {
  if (Object.keys(skillCategories.value).length > 0) return
  const res = await getSkills()
  skillCategories.value = res.data.categories || {}
}

async function loadActiveSkill() {
  skillError.value = ''
  activeSkillContent.value = ''
  activeSkillFile.value = ''
  activeSkillCategory.value = ''
  skillFiles.value = []
  expandedSkillDirs.value = new Set([''])
  activeResourceKind.value = null

  if (!activeResourceName.value) return

  skillLoading.value = true
  try {
    let preferredFile: SkillFile | undefined

    if (activeSkillName.value) {
      activeResourceKind.value = 'skill'
      await ensureSkillCategories()
      const category = findSkillCategory(activeSkillName.value)
      if (!category) {
        skillError.value = t('pipelineRun.skillNotFound', { name: activeSkillName.value })
        return
      }
      activeSkillCategory.value = category

      const filesRes = await getSkillFiles(category, activeSkillName.value)
      skillFiles.value = filesRes.data.files || []
      preferredFile = skillFiles.value.find(file => file.path === 'SKILL.md') || skillFiles.value[0]
    } else if (activeSubagentName.value) {
      activeResourceKind.value = 'subagent'
      const filesRes = await getSubAgentFiles(activeSubagentName.value)
      skillFiles.value = filesRes.data.files || []
      preferredFile =
        skillFiles.value.find(file => file.path.toLowerCase() === 'agent.md')
        || skillFiles.value.find(file => file.path.toLowerCase() === 'readme.md')
        || skillFiles.value.find(file => file.name.toLowerCase().endsWith('.md'))
        || skillFiles.value[0]
    }

    if (!preferredFile) {
      skillError.value = t('pipelineRun.skillNoFiles', { kind: activeResourceKind.value === 'subagent' ? 'SubAgent' : 'Skill', name: activeResourceName.value })
      return
    }

    expandParentDirs(preferredFile.path)
    await openSkillFile(preferredFile.path)
  } catch (e: any) {
    skillError.value = e?.response?.data?.detail || e?.message || t('pipelineRun.skillLoadFailed')
  } finally {
    skillLoading.value = false
  }
}

function expandParentDirs(filePath: string) {
  const next = new Set(expandedSkillDirs.value)
  const parts = filePath.split('/').filter(Boolean)
  let currentPath = ''
  parts.slice(0, -1).forEach((part) => {
    currentPath = currentPath ? `${currentPath}/${part}` : part
    next.add(currentPath)
  })
  expandedSkillDirs.value = next
}

function isSkillDirExpanded(path: string) {
  return expandedSkillDirs.value.has(path)
}

function toggleSkillDir(path: string) {
  const next = new Set(expandedSkillDirs.value)
  if (next.has(path)) next.delete(path)
  else next.add(path)
  expandedSkillDirs.value = next
}

async function openSkillFile(filePath: string) {
  if (!activeResourceName.value) return
  activeSkillFile.value = filePath
  activeResourcePreviewKind.value = previewKindForFile(filePath)
  skillLoading.value = true
  skillError.value = ''
  try {
    const contentRes = activeResourceKind.value === 'subagent'
      ? await readSubAgentFile(activeSubagentName.value, filePath)
      : await readSkillFile(activeSkillCategory.value, activeSkillName.value, filePath)
    activeSkillContent.value = contentRes.data.content || ''
  } catch (e: any) {
    skillError.value = e?.response?.data?.detail || e?.message || t('pipelineRun.fileReadFailed')
    activeSkillContent.value = ''
  } finally {
    skillLoading.value = false
  }
}

watch([activeSkillName, activeSubagentName, activeBottomTab], () => {
  if (activeBottomTab.value === 'skill') loadActiveSkill()
})

function artifactUrl(path: string) {
  if (!task.value) return '#'
  return createArtifactUrl(task.value.id, path)
}

async function replayPersistedNodeEvents() {
  if (!activeNodeId.value) return
  const eventsArtifact = activeArtifacts.value.find(
    artifact => artifact.name === 'events.jsonl'
      || artifact.path.endsWith('/events.jsonl'),
  )
  if (!eventsArtifact) return
  try {
    const response = await fetch(artifactUrl(eventsArtifact.path))
    if (response.ok) {
      replayNodeEventLines(activeNodeId.value, await response.text())
    }
  } catch {
    // Live events remain available even when persisted replay is unavailable.
  }
}

watch(
  [
    activeBottomTab,
    activeNodeId,
    () => activeArtifacts.value
      .map(artifact => `${artifact.path}:${artifact.size}:${artifact.modified_at}`)
      .join('|'),
  ],
  replayPersistedNodeEvents,
)

onMounted(async () => {
  const id = taskIdRef.value
  try {
    const loadedTask = await loadTask()
    if (!loadedTask) throw new Error('Task not found')

    hydrateHistoricalLogs(loadedTask)

    const runningNode = loadedTask.pipeline.nodes.find(n => n.status === 'in_progress')
    if (runningNode) activeNodeId.value = runningNode.id
    else {
      const lastCompletedIdx = loadedTask.pipeline.nodes.reduce((acc, n, i) => n.status === 'completed' ? i : acc, -1)
      if (lastCompletedIdx >= 0 && lastCompletedIdx + 1 < loadedTask.pipeline.nodes.length)
        activeNodeId.value = loadedTask.pipeline.nodes[lastCompletedIdx + 1].id
      else if (loadedTask.pipeline.nodes.length > 0)
        activeNodeId.value = loadedTask.pipeline.nodes[0].id
    }
    // Fetch process info via REST (backup for WS init, and for late subscribers)
    try {
      const procRes = await getTaskProcesses(id)
      if (procRes.data.processes && procRes.data.processes.length > 0) {
        processes.value = procRes.data.processes
      }
    } catch (_) { /* ignore — WS will deliver process_update messages */ }
    await refreshArtifacts()
    // WS connect is handled by usePipelineStream's onMounted
    startPolling(refreshArtifacts)
  } catch (e) {
    ElMessage.error(t('pipeline.taskNotFound'))
    router.push({ name: 'dashboard' })
  }
})

onUnmounted(() => {
  disconnect()
  stopPolling()
})

async function handleCancel() {
  if (!task.value) return
  try {
    await ElMessageBox.confirm(t('common.confirmCancelMsg'), t('common.confirmCancelTitle'), {
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
      type: 'warning',
    })
  } catch { return }
  try {
    await cancelTask(task.value.id)
    ElMessage.success(t('pipeline.taskCancelled'))
    refreshTask()
  } catch (e) { console.error(e) }
}

const resumingFromFailed = ref(false)

async function handleResumeFromFailed() {
  if (!task.value || resumingFromFailed.value) return
  resumingFromFailed.value = true
  try {
    await resumeTaskFromFailed(task.value.id)
    ElMessage.success(t('pipelineRun.resumedFromFailed'))
    await refreshTask()
    // Sync nodeStatuses from the refreshed task so trace reloading
    // and other watchers detect the node is live again.
    if (task.value?.pipeline?.nodes) {
      for (const n of task.value.pipeline.nodes) {
        nodeStatuses.value[n.id] = n.status
      }
    }
    await reloadTrace()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || t('pipelineRun.resumeFailed'))
    console.error(e)
  } finally {
    resumingFromFailed.value = false
  }
}

const killingProcess = ref(false)

async function handleKillProcess() {
  if (!task.value || killingProcess.value) return
  try {
    await ElMessageBox.confirm(t('common.confirmKillMsg'), t('common.confirmKillTitle'), {
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
      type: 'warning',
    })
  } catch { return }
  killingProcess.value = true
  try {
    const res = await killTaskProcess(task.value.id)
    ElMessage.success(t('pipeline.processKilled', { count: res.data.count || 1 }))
  } catch (e) {
    ElMessage.error(t('pipeline.killFailed'))
    console.error(e)
  } finally {
    killingProcess.value = false
  }
}

function handleProcessKilled() {
  ElMessage.warning(t('pipeline.processKilledWarn'))
}

const statusLabel = computed(() => {
  const s = liveStatus.value
  if (s === 'running') return t('pipeline.running')
  if (s === 'completed') return t('pipeline.completed')
  if (s === 'failed') return t('pipeline.failed')
  if (s === 'cancelled') return t('pipeline.cancelled')
  return t('pipeline.created')
})

const statusBadgeStyle = computed(() => {
  const s = liveStatus.value
  const colors: Record<string, { bg: string; text: string }> = {
    running: { bg: 'rgba(6,182,212,0.12)', text: 'var(--accent-cyan)' },
    completed: { bg: 'rgba(52,199,89,0.12)', text: 'var(--accent-green)' },
    failed: { bg: 'rgba(239,68,68,0.12)', text: 'var(--accent-red)' },
    cancelled: { bg: 'rgba(160,166,180,0.12)', text: 'var(--text-muted)' },
    created: { bg: 'rgba(249,115,22,0.12)', text: 'var(--accent-orange)' },
  }
  return colors[s || 'created'] || colors.created
})

</script>

<template>
  <div class="pipeline-run-page flex flex-col min-h-0" v-if="task">
    <TaskHeaderActions
      :scenario-name="scenarioNameByObj(task)"
      :task-id="task.id"
      :live-status="liveStatus"
      :connected="connected"
      :status-label="statusLabel"
      :status-style="statusBadgeStyle"
      :can-resume="canResumeFromFailed"
      :resuming="resumingFromFailed"
      :has-test-controls="hasScenarioTestControls"
      :has-test-execution="hasLegacyTestExecutionAction"
      @refresh="refreshTask"
      @intents="showIntentsDialog = true"
      @report="showReportDialog = true"
      @execution="showExecutionDialog = true"
      @resume="handleResumeFromFailed"
      @cancel="handleCancel"
    />

    <!-- Disconnect warning bar -->
    <div v-if="!connected && liveStatus === 'running'" class="disconnect-warn-bar">
      <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M7 1L1 12h12L7 1z" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/><path d="M7 5v3M7 10v.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
      {{ t('pipelineRun.disconnectWarn') }}
    </div>

    <section class="execution-flow-panel bg-white border-b border-[var(--border-subtle)] flex-shrink-0">
      <div class="execution-flow-header">
        <span class="text-[12px] font-medium text-[var(--text-primary)]">{{ t('pipelineRun.flowTitle') }}</span>
        <button
          class="flow-collapse-btn"
          :title="flowCollapsed ? t('pipelineRun.flowExpand') : t('pipelineRun.flowCollapse')"
          @click="flowCollapsed = !flowCollapsed"
        >
          <component :is="flowCollapsed ? ArrowDown : ArrowUp" />
        </button>
      </div>
      <div
        class="execution-flow-body"
        :class="{ 'is-collapsed': flowCollapsed }"
        :style="{ height: flowCollapsed ? '0px' : executionFlowHeight }"
      >
        <PipelineFlow
          fullscreen
          :nodes="task.pipeline.nodes"
          :node-statuses="nodeStatuses"
          :node-durations="nodeDurations"
          :remediation-states="remediationStates"
          :active-node-id="activeNodeId"
          @node-click="selectNode"
        />
      </div>
    </section>

    <!-- Process Monitor Strip -->
    <section v-if="processes.length > 0" class="bg-[#1a1a2e] border-b border-white/5">
      <div
        class="px-4 py-1.5 flex items-center justify-between cursor-pointer hover:bg-white/[0.02] transition-colors"
        @click="processExpanded = !processExpanded"
      >
        <div class="flex items-center gap-2 text-[12px]">
          <span class="text-white/40">🔧</span>
          <span class="text-white/60 font-medium">{{ t('pipeline.agentProcess') }}</span>
          <span
            v-for="proc in processes.filter(p => p.status === 'running')"
            :key="proc.pid"
            class="font-mono text-[#00d2ff] text-[11px]"
          >
            PID {{ proc.pid }}
          </span>
          <span
            v-for="proc in processes.filter(p => p.status === 'running')"
            :key="'dot-' + proc.pid"
            class="w-1.5 h-1.5 rounded-full bg-green-400 animate-pulse"
          ></span>
          <span
            v-for="proc in processes.filter(p => p.status !== 'running')"
            :key="'done-' + proc.pid"
            class="font-mono text-white/30 text-[11px]"
          >
            PID {{ proc.pid }} ({{ proc.status }})
          </span>
        </div>
        <div class="flex items-center gap-2">
          <button
            v-if="hasRunningProcess"
            class="kill-inline-btn"
            @click.stop="handleKillProcess"
          >
            {{ t('pipeline.kill') }}
          </button>
          <span class="text-white/30 text-[11px]">{{ processExpanded ? '▾' : '▸' }}</span>
        </div>
      </div>
      <div v-show="processExpanded" class="border-t border-white/5">
        <ProcessMonitorPanel
          :task-id="task.id"
          :processes="processes"
          @killed="handleProcessKilled"
        />
      </div>
    </section>

    <TaskWorkspace
      :active-tab="activeBottomTab"
      v-model:auto-scroll="autoScroll"
      v-model:sidebar-collapsed="sidebarCollapsed"
      :unread-logs="unreadLogCount"
      :active-node-id="activeNodeId"
      :show-sidebar="hasScenarioTestControls && liveStatus !== 'completed'"
      :show-test-report="hasDeclarativeTestReport"
      :agent-name="taskAgentName"
      @update:active-tab="handleWorkspaceTabChange"
    >

        <!-- Tab content: Log -->
        <div v-show="activeBottomTab === 'log'" class="flex-1 flex flex-col" style="min-height: 0;">
          <div
            v-if="activePermissionRequest"
            class="mx-3 mt-3 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-[12px] text-amber-950"
            data-testid="permission-required-banner"
          >
            <strong>{{ t('pipelineRun.permissionRequired') }}</strong>
            <p class="mt-1">{{ activePermissionRequest.message }}</p>
            <code
              v-for="pattern in activePermissionRequest.patterns || []"
              :key="pattern"
              class="mt-1 block break-all text-[11px]"
            >{{ pattern }}</code>
            <p class="mt-1 text-amber-800">{{ t('pipelineRun.permissionStopped') }}</p>
          </div>
          <IntelligentAttributionPanel
            v-if="activeNodeId === 'intelligent-attribution'"
            :task-id="task.id"
            :node-id="activeNodeId"
            :artifacts="activeArtifacts"
            :all-artifacts="artifactsByNode"
          />
          <StdoutTerminal
            v-else
            :lines="getStdoutForNode(activeNodeId || '')"
            :auto-scroll="autoScroll"
            :node-id="activeNodeId || ''"
            :task-id="task.id"
            :is-live="activeLogIsLive"
            class="flex-1"
          />
        </div>

        <!-- Tab content: structured Skill events -->
        <div
          v-show="activeBottomTab === 'event'"
          class="flex-1 overflow-auto bg-[#161622] p-4"
          data-testid="node-event-timeline"
        >
          <div
            v-if="!activeEvents.length"
            class="h-full flex items-center justify-center text-[12px] text-white/35"
          >
            {{ t('pipelineRun.eventEmpty') }}
          </div>
          <ol v-else class="space-y-2">
            <li
              v-for="(event, index) in activeEvents"
              :key="`${activeNodeId}-${index}`"
              class="rounded-md border border-white/10 bg-white/[0.03] px-3 py-2 text-[12px] text-white/75"
            >
              <div class="flex items-center gap-2">
                <span class="font-mono text-[#00d2ff]">{{ event.type }}</span>
                <span v-if="event.phase" class="text-white/45">{{ event.phase }}</span>
                <span v-if="event.round != null" class="text-white/45">R{{ event.round }}</span>
                <span v-if="event.progress != null" class="ml-auto text-white/55">{{ event.progress }}%</span>
              </div>
              <p v-if="event.message" class="mt-1 whitespace-pre-wrap">{{ event.message }}</p>
              <pre v-if="event.raw !== undefined" class="mt-1 whitespace-pre-wrap break-all text-white/50">{{ JSON.stringify(event.raw, null, 2) }}</pre>
            </li>
          </ol>
        </div>

        <!-- Tab content: session trace -->
        <div
          v-show="activeBottomTab === 'trace'"
          class="flex min-h-0 flex-1 bg-[#161622]"
          data-testid="node-trace-panel"
        >
          <!-- Loading -->
          <div
            v-if="traceLoading"
            class="flex h-full w-full items-center justify-center text-[12px] text-white/35"
          >
            {{ t('pipelineRun.traceLoading') }}
          </div>
          <!-- Error -->
          <div
            v-else-if="traceError"
            class="flex h-full w-full flex-col items-center justify-center gap-3 text-[12px] text-white/50"
          >
            <span class="text-red-400">{{ traceError }}</span>
            <button
              type="button"
              class="rounded border border-white/15 px-3 py-1 text-[11px] text-white/60 hover:bg-white/5"
              @click="reloadTrace()"
            >{{ t('pipelineRun.traceRetry') }}</button>
          </div>
          <!-- Empty -->
          <div
            v-else-if="!activeTrace || !activeTrace.messages.length"
            class="flex h-full w-full items-center justify-center text-[12px] text-white/35"
          >
            {{ t('pipelineRun.traceEmpty') }}
          </div>
          <!-- Trace content: left-right split -->
          <template v-else>
            <!-- Left: overview + message list -->
            <div class="flex min-w-0 flex-1 flex-col overflow-hidden">
              <!-- Overview bar -->
              <div class="flex flex-wrap items-center gap-1.5 border-b border-white/8 px-3 py-2">
                <span
                  v-if="activeTrace.adapter"
                  class="rounded border border-cyan-400/20 bg-cyan-400/8 px-2 py-0.5 text-[10px] text-cyan-300"
                >{{ activeTrace.adapter }}</span>
                <span
                  v-for="skill in activeTrace.skills"
                  :key="skill.name"
                  class="rounded border border-violet-400/20 bg-violet-400/8 px-2 py-0.5 text-[10px] text-violet-300"
                >{{ skill.name }}</span>
                <span
                  v-for="mcp in activeTrace.mcp_servers"
                  :key="mcp.name"
                  :class="[
                    'rounded border px-2 py-0.5 text-[10px]',
                    mcp.enabled === false
                      ? 'border-white/10 bg-white/5 text-white/30 line-through'
                      : 'border-amber-400/20 bg-amber-400/8 text-amber-300',
                  ]"
                >{{ mcp.name }}</span>
                <span
                  v-for="ca in activeTrace.companion_agents"
                  :key="ca.name"
                  class="rounded border border-emerald-400/20 bg-emerald-400/8 px-2 py-0.5 text-[10px] text-emerald-300"
                >{{ ca.name }}</span>
                <span
                  v-if="traceIsLive"
                  class="inline-flex items-center gap-1 text-[10px] text-cyan-400"
                >
                  <span class="h-1.5 w-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  LIVE
                </span>
                <span
                  v-if="activeTrace.duration_seconds != null"
                  class="ml-auto font-mono text-[10px] text-white/40"
                >{{ formatDuration(activeTrace.duration_seconds) }}</span>
                <span
                  v-if="activeTrace.trace_completeness === 'partial'"
                  class="rounded border border-amber-400/20 bg-amber-400/5 px-1.5 py-0.5 text-[9px] text-amber-300/60"
                  :title="t('pipelineRun.tracePartialHint')"
                >{{ t('pipelineRun.tracePartial') }}</span>
              </div>
              <!-- Message list (one row per message, with round collapse) -->
              <div class="min-h-0 flex-1 overflow-y-auto">
                <template v-for="item in visibleTraceMessages" :key="item.msg.id">
                  <!-- Round separator (clickable to fold/unfold) -->
                  <div
                    v-if="item.msg.role === 'round-separator'"
                    class="flex cursor-pointer select-none items-center gap-2 border-y border-white/8 bg-white/[0.02] px-3 py-1.5 transition-colors hover:bg-white/[0.04]"
                    @click="toggleRound(item.msg.round!)"
                  >
                    <svg
                      :class="['h-3 w-3 shrink-0 transition-transform text-cyan-400/60', isRoundCollapsed(item.msg.round!) ? '' : 'rotate-90']"
                      viewBox="0 0 12 12" fill="none"
                    ><path d="M4 2L8 6L4 10" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                    <span class="font-mono text-[10px] text-cyan-400/70">第 {{ item.msg.round }} 轮</span>
                    <span
                      v-if="item.msg.duration_seconds != null"
                      :class="['font-mono text-[9px]', durationColorClass(item.msg.duration_seconds)]"
                    >{{ formatDuration(item.msg.duration_seconds) }}</span>
                    <span v-if="item.msg.tool_calls_count" class="font-mono text-[9px] text-amber-300/50">{{ item.msg.tool_calls_count }} tools</span>
                    <span v-if="item.msg.llm_steps_count" class="font-mono text-[9px] text-white/30">{{ item.msg.llm_steps_count }} steps</span>
                    <span v-if="item.msg.llm_tokens" class="font-mono text-[9px] text-white/20">in {{ item.msg.llm_tokens.input }} / out {{ item.msg.llm_tokens.output }}</span>
                    <span
                      v-if="item.msg.prompt"
                      class="ml-auto shrink-0 cursor-pointer rounded border border-white/10 px-1.5 py-0.5 text-[9px] text-white/30 hover:text-white/60 hover:border-white/20"
                      @click.stop="selectTraceByOriginalIdx(item.originalIndex)"
                    >提示词</span>
                    <span
                      v-if="item.msg.diagnostics?.length"
                      class="shrink-0 cursor-pointer rounded border border-red-400/20 bg-red-400/5 px-1.5 py-0.5 text-[9px] text-red-400/60 hover:text-red-300 hover:border-red-400/40"
                      @click.stop="diagFilter = 'error'; expandedDiags.clear(); selectedDiagnostics = { round: item.msg.round!, items: item.msg.diagnostics }"
                    >⚠ {{ item.msg.diagnostics.length }}</span>
                  </div>
                  <!-- Normal message row -->
                  <button
                    v-else
                    type="button"
                    :data-trace-idx="item.originalIndex"
                    :class="[
                      'flex w-full items-center gap-2 border-l-2 px-3 py-2 text-left text-[11px] transition-colors',
                      selectedTraceIdx === item.originalIndex
                        ? 'border-cyan-400 bg-cyan-400/8'
                        : 'border-transparent hover:bg-white/[0.03]',
                      traceBorderClass(item.msg.role),
                    ]"
                    @click="selectTraceByOriginalIdx(item.originalIndex)"
                  >
                    <span :class="item.msg.parts[0]?.status === 'failed' || item.msg.parts[0]?.status === 'error' ? 'text-red-400' : 'text-emerald-300/70'" class="w-20 shrink-0 font-mono">{{ item.msg.role }}</span>
                    <span class="shrink-0 font-mono text-white/35">{{ tracePartLabel(item.msg) }}</span>
                    <span class="min-w-0 flex-1 truncate text-white/50">{{ traceSummary(item.msg) }}</span>
                    <span v-if="item.msg.timestamp" class="shrink-0 font-mono text-white/20">{{ formatTraceTime(item.msg.timestamp) }}</span>
                    <span v-if="item.msg.duration_seconds != null" :class="['shrink-0 font-mono', durationColorClass(item.msg.duration_seconds)]">{{ item.msg.duration_seconds }}s</span>
                  </button>
                </template>
              </div>
            </div>

            <!-- Right: detail panel -->
            <div class="flex w-[480px] shrink-0 flex-col overflow-hidden border-l border-white/8">
              <!-- Diagnostics overlay (when viewing round diagnostics) -->
              <template v-if="selectedDiagnostics">
                <div class="flex items-center gap-2 border-b border-red-400/10 px-3 py-2">
                  <button
                    type="button"
                    class="shrink-0 rounded border border-white/10 px-1.5 py-0.5 text-[9px] text-white/40 hover:text-white/70 hover:border-white/20"
                    @click="selectedDiagnostics = null"
                  >← 返回</button>
                  <span class="font-mono text-[11px] text-red-400/70">⚠ Diagnostics</span>
                  <span class="font-mono text-[10px] text-white/30">第 {{ selectedDiagnostics.round }} 轮</span>
                  <span class="ml-auto font-mono text-[10px] text-red-300/40">{{ filteredDiagnostics.length }} / {{ selectedDiagnostics.items.length }}</span>
                </div>
                <!-- Filter buttons -->
                <div class="flex items-center gap-1 border-b border-white/5 px-3 py-1.5">
                  <button
                    v-for="opt in [
                      { key: 'error', label: 'ERROR', count: selectedDiagnostics.items.filter(d => d.level === 'error').length, cls: 'red' },
                      { key: 'warn', label: 'WARN', count: selectedDiagnostics.items.filter(d => d.level === 'warn').length, cls: 'amber' },
                      { key: 'all', label: 'ALL', count: selectedDiagnostics.items.length, cls: 'white' },
                    ]"
                    :key="opt.key"
                    :class="[
                      'rounded px-1.5 py-0.5 font-mono text-[9px] border transition-colors',
                      diagFilter === opt.key
                        ? opt.cls === 'red' ? 'bg-red-400/15 border-red-400/40 text-red-300' : opt.cls === 'amber' ? 'bg-amber-400/15 border-amber-400/40 text-amber-300' : 'bg-white/10 border-white/30 text-white/70'
                        : 'border-white/8 text-white/25 hover:text-white/50',
                    ]"
                    @click="diagFilter = opt.key as 'error' | 'warn' | 'all'; expandedDiags.clear()"
                  >{{ opt.label }} {{ opt.count }}</button>
                </div>
                <div class="min-h-0 flex-1 overflow-y-auto px-3 py-2">
                  <div
                    v-for="(diag, di) in filteredDiagnostics"
                    :key="di"
                    :class="[
                      'mb-1.5 rounded border px-2 py-1 cursor-pointer transition-colors',
                      diag.level === 'error'
                        ? 'border-red-400/15 bg-red-400/[0.05] hover:bg-red-400/[0.08]'
                        : 'border-amber-400/15 bg-amber-400/[0.05] hover:bg-amber-400/[0.08]',
                    ]"
                    @click="toggleDiagExpand(di)"
                  >
                    <div class="flex items-center gap-2">
                      <span :class="diag.level === 'error' ? 'text-red-400 font-mono text-[10px] shrink-0' : 'text-amber-400 font-mono text-[10px] shrink-0'">{{ diag.level === 'error' ? 'ERROR' : 'WARN' }}</span>
                      <span v-if="diag.timestamp" class="font-mono text-[9px] text-white/20 shrink-0">{{ formatTraceTime(diag.timestamp) }}</span>
                      <span
                        :class="[
                          'min-w-0 flex-1 truncate font-mono text-[11px]',
                          diag.level === 'error' ? 'text-red-300/50' : 'text-amber-300/50',
                        ]"
                      >{{ diag.message }}</span>
                      <svg
                        class="h-3 w-3 shrink-0 text-white/30 transition-transform"
                        :class="expandedDiags.has(di) ? 'rotate-180' : ''"
                        viewBox="0 0 12 12" fill="none"
                        @click.stop="toggleDiagExpand(di)"
                      ><path d="M3 4.5L6 7.5L9 4.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                      <svg
                        class="h-3 w-3 shrink-0 cursor-pointer text-white/20 hover:text-white/50"
                        viewBox="0 0 12 12" fill="none"
                        @click.stop="copyDiagMessage(diag.message)"
                      ><rect x="3" y="2" width="6" height="8" rx="1" stroke="currentColor" stroke-width="1.2"/><path d="M5 2V1.5C5 1.2 5.2 1 5.5 1H9C9.3 1 9.5 1.2 9.5 1.5V9" stroke="currentColor" stroke-width="1.2" fill="none"/></svg>
                    </div>
                    <pre
                      v-if="expandedDiags.has(di)"
                      :class="[
                        'mt-1 whitespace-pre-wrap break-all font-mono text-[11px]',
                        diag.level === 'error' ? 'text-red-300/60' : 'text-amber-300/60',
                      ]"
                    >{{ diag.message }}</pre>
                  </div>
                </div>
              </template>
              <!-- Normal detail view -->
              <template v-else>
              <!-- Detail header -->
              <div
                v-if="selectedTraceMsg"
                class="flex items-center gap-2 border-b border-white/8 px-3 py-2"
              >
                <span :class="traceRoleClass(selectedTraceMsg.role)" class="text-[12px] font-medium">{{ selectedTraceMsg.role }}</span>
                <span v-if="selectedTraceMsg.agent" class="text-[11px] text-white/35">{{ selectedTraceMsg.agent }}</span>
                <span v-if="selectedTraceMsg.step_id" class="text-[11px] text-white/25">· {{ selectedTraceMsg.step_id }}</span>
                <span
                  v-if="selectedTraceMsg.tokens"
                  class="ml-auto font-mono text-[10px] text-white/30"
                >in {{ selectedTraceMsg.tokens.input }} / out {{ selectedTraceMsg.tokens.output }} / reason {{ selectedTraceMsg.tokens.reasoning }}</span>
              </div>
              <!-- Detail content -->
              <div class="min-h-0 flex-1 overflow-y-auto px-3 py-2">
                <template v-if="selectedTraceMsg">
                  <!-- Round separator: show prompt -->
                  <div v-if="selectedTraceMsg.role === 'round-separator' && selectedTraceMsg.prompt">
                    <div class="mb-2 text-[11px] text-white/30">提示词
                      <span v-if="selectedTraceMsg.prompt_skill" class="ml-1.5 text-violet-300/60">{{ selectedTraceMsg.prompt_skill }}</span>
                    </div>
                    <pre class="whitespace-pre-wrap break-all rounded border border-white/8 bg-white/[0.02] px-3 py-2 text-[10px] text-white/45 font-mono">{{ selectedTraceMsg.prompt }}</pre>
                  </div>
                  <template v-else>
                  <div
                    v-for="(part, pi) in selectedTraceMsg.parts"
                    :key="pi"
                    class="mb-2"
                  >
                    <!-- text -->
                    <div v-if="part.type === 'text'" class="whitespace-pre-wrap break-words text-[12px] text-white/70">
                      {{ part.text }}
                    </div>
                    <!-- reasoning -->
                    <div
                      v-else-if="part.type === 'reasoning'"
                      class="rounded border border-violet-400/10 bg-violet-400/[0.03]"
                    >
                      <div class="flex items-center gap-1.5 px-2 py-1">
                        <span class="cursor-pointer select-none text-[11px] text-violet-300/60 hover:text-violet-300/90" @click="toggleReasoningExpand(pi)">{{ t('pipelineRun.traceReasoning') }}</span>
                        <svg
                          class="ml-auto h-3 w-3 shrink-0 cursor-pointer text-white/20 hover:text-white/50"
                          viewBox="0 0 12 12" fill="none"
                          @click="copyDiagMessage(part.text || '')"
                        ><rect x="3" y="2" width="6" height="8" rx="1" stroke="currentColor" stroke-width="1.2"/><path d="M5 2V1.5C5 1.2 5.2 1 5.5 1H9C9.3 1 9.5 1.2 9.5 1.5V9" stroke="currentColor" stroke-width="1.2" fill="none"/></svg>
                        <svg
                          class="h-3 w-3 shrink-0 cursor-pointer text-white/30 transition-transform"
                          :class="collapsedReasonings.has(`${pi}`) ? '' : 'rotate-180'"
                          viewBox="0 0 12 12" fill="none"
                          @click="toggleReasoningExpand(pi)"
                        ><path d="M3 4.5L6 7.5L9 4.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                      </div>
                      <pre
                        v-show="!collapsedReasonings.has(`${pi}`)"
                        class="whitespace-pre-wrap break-words border-t border-violet-400/10 px-2 py-1.5 text-[11px] text-violet-200/50 font-mono"
                      >{{ part.text }}</pre>
                    </div>
                    <!-- tool -->
                    <div
                      v-else-if="part.type === 'tool'"
                      class="rounded border border-white/8 bg-white/[0.02]"
                    >
                      <div class="flex cursor-pointer select-none items-center gap-1.5 px-2 py-1 text-[11px]" @click="togglePartExpand(pi)">
                        <span :class="traceToolStatusClass(part.status)">{{ traceToolMarker(part.status) }}</span>
                        <span class="font-mono text-white/60">{{ part.tool }}</span>
                        <span v-if="part.title" class="text-white/40">· {{ part.title }}</span>
                        <svg
                          class="ml-auto h-3 w-3 shrink-0 text-white/30 transition-transform"
                          :class="collapsedParts.has(`${pi}`) ? '' : 'rotate-180'"
                          viewBox="0 0 12 12" fill="none"
                        ><path d="M3 4.5L6 7.5L9 4.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                      </div>
                      <div
                        v-show="!collapsedParts.has(`${pi}`)"
                        class="space-y-1 border-t border-white/8 px-2 py-1.5 text-[11px]"
                      >
                        <div v-if="part.input">
                          <div class="flex items-center gap-1.5">
                            <span class="cursor-pointer select-none text-white/30 hover:text-white/50" @click="toggleSubExpand(pi, 'input')">input</span>
                            <svg
                              class="ml-auto h-3 w-3 shrink-0 cursor-pointer text-white/20 hover:text-white/50"
                              viewBox="0 0 12 12" fill="none"
                              @click="copyDiagMessage(traceFormatValue(part.input))"
                            ><rect x="3" y="2" width="6" height="8" rx="1" stroke="currentColor" stroke-width="1.2"/><path d="M5 2V1.5C5 1.2 5.2 1 5.5 1H9C9.3 1 9.5 1.2 9.5 1.5V9" stroke="currentColor" stroke-width="1.2" fill="none"/></svg>
                            <svg
                              class="h-3 w-3 shrink-0 cursor-pointer text-white/30 transition-transform"
                              :class="collapsedSubs.has(`${pi}-input`) ? '' : 'rotate-180'"
                              viewBox="0 0 12 12" fill="none"
                              @click="toggleSubExpand(pi, 'input')"
                            ><path d="M3 4.5L6 7.5L9 4.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                          </div>
                          <pre v-show="!collapsedSubs.has(`${pi}-input`)" class="mt-0.5 whitespace-pre-wrap break-all rounded bg-black/20 px-1.5 py-1 text-white/45 font-mono">{{ traceFormatValue(part.input) }}</pre>
                        </div>
                        <div v-if="part.output">
                          <div class="flex items-center gap-1.5">
                            <span class="cursor-pointer select-none text-white/30 hover:text-white/50" @click="toggleSubExpand(pi, 'output')">output</span>
                            <svg
                              class="ml-auto h-3 w-3 shrink-0 cursor-pointer text-white/20 hover:text-white/50"
                              viewBox="0 0 12 12" fill="none"
                              @click="copyDiagMessage(traceFormatValue(part.output))"
                            ><rect x="3" y="2" width="6" height="8" rx="1" stroke="currentColor" stroke-width="1.2"/><path d="M5 2V1.5C5 1.2 5.2 1 5.5 1H9C9.3 1 9.5 1.2 9.5 1.5V9" stroke="currentColor" stroke-width="1.2" fill="none"/></svg>
                            <svg
                              class="h-3 w-3 shrink-0 cursor-pointer text-white/30 transition-transform"
                              :class="collapsedSubs.has(`${pi}-output`) ? '' : 'rotate-180'"
                              viewBox="0 0 12 12" fill="none"
                              @click="toggleSubExpand(pi, 'output')"
                            ><path d="M3 4.5L6 7.5L9 4.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                          </div>
                          <pre v-show="!collapsedSubs.has(`${pi}-output`)" class="mt-0.5 whitespace-pre-wrap break-all rounded bg-black/20 px-1.5 py-1 text-white/45 font-mono">{{ traceFormatValue(part.output) }}</pre>
                        </div>
                        <div v-if="part.error">
                          <div class="flex items-center gap-1.5">
                            <span class="cursor-pointer select-none text-red-400/60 hover:text-red-400/80" @click="toggleSubExpand(pi, 'error')">error</span>
                            <svg
                              class="ml-auto h-3 w-3 shrink-0 cursor-pointer text-white/20 hover:text-white/50"
                              viewBox="0 0 12 12" fill="none"
                              @click="copyDiagMessage(traceFormatValue(part.error))"
                            ><rect x="3" y="2" width="6" height="8" rx="1" stroke="currentColor" stroke-width="1.2"/><path d="M5 2V1.5C5 1.2 5.2 1 5.5 1H9C9.3 1 9.5 1.2 9.5 1.5V9" stroke="currentColor" stroke-width="1.2" fill="none"/></svg>
                            <svg
                              class="h-3 w-3 shrink-0 cursor-pointer text-white/30 transition-transform"
                              :class="collapsedSubs.has(`${pi}-error`) ? '' : 'rotate-180'"
                              viewBox="0 0 12 12" fill="none"
                              @click="toggleSubExpand(pi, 'error')"
                            ><path d="M3 4.5L6 7.5L9 4.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                          </div>
                          <pre v-show="!collapsedSubs.has(`${pi}-error`)" class="mt-0.5 whitespace-pre-wrap break-all rounded bg-red-900/10 px-1.5 py-1 text-red-300/50 font-mono">{{ traceFormatValue(part.error) }}</pre>
                        </div>
                      </div>
                    </div>
                    <!-- error -->
                    <div
                      v-else-if="part.type === 'error'"
                      class="rounded border border-red-400/15 bg-red-400/[0.05] px-2 py-1 text-[12px] text-red-300/70"
                    >{{ part.text }}</div>
                    <!-- diagnostic (adapter WARN/ERROR) -->
                    <div
                      v-else-if="part.type === 'diagnostic'"
                      class="rounded border border-red-400/15 bg-red-400/[0.05] px-2 py-1.5"
                    >
                      <span :class="part.status === 'error' ? 'text-red-400 font-mono text-[10px]' : 'text-amber-400 font-mono text-[10px]'">{{ part.status === 'error' ? 'ERROR' : 'WARN' }}</span>
                      <pre class="mt-1 whitespace-pre-wrap break-all text-[11px] text-red-300/60 font-mono">{{ part.text }}</pre>
                    </div>
                    <!-- unknown -->
                    <details
                      v-else
                      class="rounded border border-white/5 bg-white/[0.01]" open
                    >
                      <summary class="cursor-pointer select-none px-2 py-1 text-[11px] text-white/30">{{ part.type }}</summary>
                      <pre class="whitespace-pre-wrap break-all border-t border-white/5 px-2 py-1 text-[11px] text-white/40 font-mono">{{ JSON.stringify(part, null, 2) }}</pre>
                    </details>
                  </div>
                </template>
                </template>
                <div v-else class="flex h-full items-center justify-center text-white/30">
                  {{ t('pipelineRun.traceNoSelection') }}
                </div>
              </div>
              </template>
            </div>
          </template>
        </div>

        <!-- Tab content: nested coding-agent executions -->
        <div
          v-show="activeBottomTab === 'agent'"
          class="flex min-h-0 flex-1 overflow-hidden bg-[#161622]"
          data-testid="node-subagent-timeline"
        >
          <div
            v-if="!activeSubagentSessions.length"
            class="h-full flex items-center justify-center text-[12px] text-white/35"
          >
            {{ t('pipelineRun.subagentEmpty') }}
          </div>
          <template v-else>
            <aside class="w-[300px] shrink-0 overflow-auto border-r border-white/10 p-3">
              <button
                v-for="(event, index) in activeSubagentSessions"
                :key="event.session_id || `${activeNodeId}-subagent-${index}`"
                type="button"
                class="mb-2 w-full rounded-md border px-3 py-3 text-left text-[12px] transition"
                :class="selectedSubagentSessionId === event.session_id
                  ? 'border-cyan-400/35 bg-cyan-400/10'
                  : 'border-white/10 bg-white/[0.025] hover:bg-white/[0.05]'"
                @click="selectSubagent(event, true)"
              >
                <div class="flex items-center gap-2">
                  <span class="truncate font-mono text-cyan-300">
                    {{ event.agent_name || 'subagent' }}
                  </span>
                  <span
                    class="ml-auto rounded px-1.5 py-0.5 text-[9px] uppercase"
                    :class="event.status === 'completed'
                      ? 'bg-emerald-400/10 text-emerald-300'
                      : event.status === 'failed'
                        ? 'bg-red-400/10 text-red-300'
                        : 'bg-amber-400/10 text-amber-300'"
                  >
                    {{ event.status || 'unknown' }}
                  </span>
                </div>
                <div class="mt-2 line-clamp-2 text-white/60">{{ event.message }}</div>
                <div class="mt-2 flex items-center gap-2 text-[10px] text-white/30">
                  <span class="truncate font-mono">{{ event.session_id }}</span>
                  <span v-if="event.duration_seconds != null" class="ml-auto shrink-0">
                    {{ Number(event.duration_seconds).toFixed(1) }}s
                  </span>
                </div>
              </button>
            </aside>

            <section class="min-w-0 flex-1 overflow-auto p-5">
              <div
                v-if="subagentConversationLoading"
                class="flex h-full items-center justify-center text-[12px] text-white/40"
              >
                {{ t('pipelineRun.subagentConversationLoading') }}
              </div>
              <div
                v-else-if="subagentConversationError"
                class="rounded-md border border-red-400/20 bg-red-400/5 p-3 text-[12px] text-red-300"
              >
                {{ subagentConversationError }}
              </div>
              <div v-else-if="selectedSubagentConversation">
                <header class="mb-5 border-b border-white/10 pb-4">
                  <div class="flex flex-wrap items-center gap-2">
                    <span class="font-mono text-[13px] text-cyan-300">
                      {{ selectedSubagentConversation.agent_name || selectedSubagentEvent?.agent_name }}
                    </span>
                    <span class="text-[13px] text-white/70">
                      {{ selectedSubagentConversation.title || selectedSubagentEvent?.message }}
                    </span>
                  </div>
                  <div class="mt-2 font-mono text-[10px] text-white/30">
                    {{ selectedSubagentConversation.session_id }}
                  </div>
                </header>

                <ol class="mx-auto max-w-[980px] space-y-4">
                  <li
                    v-for="message in selectedSubagentConversation.messages"
                    :key="message.id"
                    class="flex"
                    :class="message.role === 'user' ? 'justify-end' : 'justify-start'"
                  >
                    <article
                      class="max-w-[92%] rounded-lg border p-3 text-[12px]"
                      :class="message.role === 'user'
                        ? 'border-blue-400/20 bg-blue-400/10 text-blue-50/85'
                        : 'border-white/10 bg-white/[0.035] text-white/75'"
                    >
                      <div class="mb-2 text-[10px] uppercase tracking-wide text-white/35">
                        {{ message.role === 'user'
                          ? t('pipelineRun.subagentUser')
                          : message.agent || t('pipelineRun.subagentAssistant') }}
                      </div>
                      <template v-for="(part, partIndex) in message.parts" :key="partIndex">
                        <div
                          v-if="part.type === 'text'"
                          class="whitespace-pre-wrap break-words leading-5"
                        >{{ part.text }}</div>
                        <details
                          v-else-if="part.type === 'reasoning'"
                          class="mt-2 rounded border border-violet-400/15 bg-violet-400/5"
                        >
                          <summary class="cursor-pointer px-3 py-2 text-violet-300">
                            {{ t('pipelineRun.subagentReasoning') }}
                          </summary>
                          <pre class="whitespace-pre-wrap break-words border-t border-violet-400/10 p-3 font-sans leading-5 text-white/60">{{ part.text }}</pre>
                        </details>
                        <details
                          v-else-if="part.type === 'tool'"
                          class="mt-2 rounded border border-white/10 bg-black/20"
                        >
                          <summary class="flex cursor-pointer items-center gap-2 px-3 py-2">
                            <span class="font-mono text-amber-300">{{ part.tool }}</span>
                            <span class="truncate text-white/55">{{ part.title }}</span>
                            <span class="ml-auto text-[9px] uppercase text-white/30">{{ part.status }}</span>
                          </summary>
                          <div class="space-y-3 border-t border-white/10 p-3">
                            <div v-if="part.input !== undefined">
                              <div class="mb-1 text-[10px] uppercase text-white/30">
                                {{ t('pipelineRun.subagentToolInput') }}
                              </div>
                              <pre class="max-h-[360px] overflow-auto whitespace-pre-wrap break-all text-[11px] text-white/55">{{ displayConversationValue(part.input) }}</pre>
                            </div>
                            <div v-if="part.output !== undefined || part.error !== undefined">
                              <div class="mb-1 text-[10px] uppercase text-white/30">
                                {{ t('pipelineRun.subagentToolOutput') }}
                              </div>
                              <pre class="max-h-[420px] overflow-auto whitespace-pre-wrap break-all text-[11px] text-white/55">{{ displayConversationValue(part.error ?? part.output) }}</pre>
                            </div>
                          </div>
                        </details>
                      </template>
                    </article>
                  </li>
                </ol>
              </div>
              <div
                v-else
                class="flex h-full items-center justify-center text-[12px] text-white/40"
              >
                <pre
                  v-if="selectedSubagentEvent?.summary"
                  class="max-w-[980px] whitespace-pre-wrap break-words rounded-md border border-white/10 bg-white/[0.025] p-4 font-sans leading-5 text-white/65"
                >{{ selectedSubagentEvent.summary }}</pre>
                <span v-else>{{ t('pipelineRun.subagentConversationEmpty') }}</span>
              </div>
            </section>
          </template>
        </div>

        <div
          v-show="activeBottomTab === 'gate'"
          class="flex-1 overflow-hidden"
        >
          <NodeGatePanel
            :task-id="task.id"
            :artifacts="activeArtifacts"
          />
        </div>

        <!-- Tab content: Skills -->
        <div v-show="activeBottomTab === 'skill'" class="skill-panel flex-1 overflow-hidden bg-white flex flex-col">
          <div class="skill-panel-header">
            <div>
              <div class="skill-panel-title">{{ activePipelineNode ? nodeName(activePipelineNode) : t('pipelineRun.selectNodeHint') }}</div>
              <div class="skill-panel-subtitle">
                <span v-if="activeNodeId" class="font-mono">{{ activeNodeId }}</span>
                <span v-if="activeSkillName" class="skill-chip">Skill: {{ activeSkillName }}</span>
                <span v-for="agent in activeAgentItems" :key="agent.label" class="skill-chip is-agent">
                  {{ agent.label }}: {{ agent.value }}
                </span>
              </div>
            </div>
            <el-button
              size="small"
              :disabled="!activeResourceName"
              :loading="skillLoading"
              @click="loadActiveSkill"
            >{{ t('pipelineRun.refresh') }}</el-button>
          </div>
          <div class="skill-panel-body">
            <div v-if="!activeNodeId" class="skill-empty">{{ t('pipelineRun.noNodeSelected') }}</div>
            <div v-else-if="skillLoading" class="skill-empty">{{ t('pipelineRun.loadingHint') }}</div>
            <div v-else-if="skillError" class="skill-empty is-error">{{ skillError }}</div>
            <div v-else-if="!activeResourceName" class="skill-empty">
              <div>{{ t('pipelineRun.noSkillBound') }}</div>
              <div v-if="activeAgentItems.length" class="skill-agent-list">
                <span v-for="agent in activeAgentItems" :key="agent.label" class="skill-chip is-agent">
                  {{ agent.label }}: {{ agent.value }}
                </span>
              </div>
            </div>
            <div v-else class="skill-browser">
              <aside class="skill-tree-pane">
                <div class="skill-tree-title">{{ activeResourceKind === 'subagent' ? t('pipelineRun.subAgentDirTitle') : t('pipelineRun.skillDirTitle') }}</div>
                <div class="skill-tree">
                  <button
                    v-for="row in visibleSkillTreeRows"
                    :key="row.node.path"
                    type="button"
                    class="skill-tree-row"
                    :class="[
                      row.node.type === 'directory' ? 'is-directory' : 'is-file',
                      { active: activeSkillFile === row.node.path },
                    ]"
                    :style="{ '--tree-depth': row.depth }"
                    @click="row.node.type === 'directory' ? toggleSkillDir(row.node.path) : openSkillFile(row.node.path)"
                  >
                    <span class="skill-tree-caret">
                      {{ row.node.type === 'directory' ? (isSkillDirExpanded(row.node.path) ? '▾' : '▸') : '' }}
                    </span>
                    <span class="skill-tree-icon">{{ row.node.type === 'directory' ? 'DIR' : 'FILE' }}</span>
                    <span class="skill-tree-name" :title="row.node.path">{{ row.node.name }}</span>
                  </button>
                </div>
              </aside>
              <section class="skill-preview-pane">
                <div class="skill-preview-toolbar">
                  <span class="skill-preview-file" :title="activeSkillFile">{{ activeSkillFile || t('pipelineRun.selectFileHint') }}</span>
                  <span class="skill-preview-size">{{ skillFiles.length }} files</span>
                </div>
                <article
                  v-if="activeSkillFile && activeResourcePreviewKind === 'markdown'"
                  class="skill-markdown-body"
                  v-html="activeSkillHtml"
                ></article>
                <pre
                  v-else-if="activeSkillFile && activeResourcePreviewKind === 'code'"
                  class="skill-code-body"
                ><code v-html="activeSkillHtml"></code></pre>
                <pre
                  v-else-if="activeSkillFile"
                  class="skill-text-body"
                >{{ activeSkillContent }}</pre>
                <div v-else class="skill-empty">{{ t('pipelineRun.selectFileHint') }}</div>
              </section>
            </div>
          </div>
        </div>

        <!-- Tab content: Artifacts -->
        <div
          v-show="activeBottomTab === 'artifact' || activeBottomTab === 'test-report'"
          class="flex-1 overflow-hidden bg-white flex flex-col"
        >
          <NodeOutputBrowser
            :task-id="task.id"
            :node-id="activeNodeId"
            :artifacts="activeArtifacts"
            :loading="artifactsLoading"
            :title="activeArtifactFileTitle"
            :empty-text="artifactEmptyText"
            :selected-path="selectedArtifactPath"
            :show-list="activeBottomTab !== 'test-report'"
            @refresh="refreshArtifacts"
            @update:selected-path="selectedArtifactPath = $event"
          />
        </div>

      <template #sidebar>
        <DeviceScreencastPanel
          class="flex-1 min-h-0"
        />
      </template>
    </TaskWorkspace>
  </div>

  <!-- Skeleton loading state -->
  <div v-else class="skeleton-page flex flex-col h-full">
    <div class="skeleton-header"></div>
    <div class="skeleton-flow">
      <div class="skeleton-node"></div>
      <div class="skeleton-arrow"></div>
      <div class="skeleton-node"></div>
      <div class="skeleton-arrow"></div>
      <div class="skeleton-node"></div>
      <div class="skeleton-arrow"></div>
      <div class="skeleton-node"></div>
    </div>
    <div class="skeleton-tabs">
      <div class="skeleton-tab"></div>
      <div class="skeleton-tab"></div>
      <div class="skeleton-tab"></div>
    </div>
    <div class="skeleton-terminal">
      <div class="skeleton-line"></div>
      <div class="skeleton-line"></div>
      <div class="skeleton-line"></div>
      <div class="skeleton-line"></div>
      <div class="skeleton-line"></div>
    </div>
  </div>

  <TestIntentsDialog
    v-model="showIntentsDialog"
    :task-id="task?.id || ''"
  />
  <TestExecutionDialog
    v-model="showExecutionDialog"
    :task-id="task?.id || ''"
  />
  <TestReportDialog
    v-model="showReportDialog"
    :task-id="task?.id || ''"
  />
</template>

<style scoped>
.pipeline-run-page {
  min-height: 100%;
  overflow-y: visible;
}

/* ===== Disconnect warning bar ===== */
.disconnect-warn-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 24px;
  background: rgba(249, 115, 22, 0.08);
  border-bottom: 1px solid rgba(249, 115, 22, 0.2);
  color: #b45309;
  font-size: 12px;
  font-weight: 500;
  flex-shrink: 0;
}

/* ===== Execution flow ===== */
.execution-flow-panel { background: #fff; }
.execution-flow-header { display: flex; align-items: center; justify-content: space-between; min-height: 34px; padding: 0 16px; border-bottom: 1px solid var(--border-subtle, #e5e7eb); }
.flow-collapse-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border: 1px solid transparent;
  border-radius: 6px;
  color: var(--text-muted);
  transition: color 0.16s ease, background 0.16s ease, border-color 0.16s ease, transform 0.16s ease;
}
.flow-collapse-btn:hover {
  background: rgba(44, 123, 229, 0.08);
  border-color: rgba(44, 123, 229, 0.16);
  color: var(--accent-blue);
  transform: translateY(-1px);
}
.flow-collapse-btn :deep(svg) {
  width: 15px;
  height: 15px;
}
.execution-flow-body {
  height: clamp(280px, 38vh, 380px);
  min-height: 280px;
  overflow: hidden;
  transition: height 0.24s ease, opacity 0.18s ease;
}
.execution-flow-body.is-collapsed {
  min-height: 0;
  opacity: 0;
}
.execution-flow-body :deep(.pipeline-flow-shell),
.execution-flow-body :deep(.pipeline-flow-shell.is-fullscreen) {
  height: 100%;
  min-height: 0;
  transition: transform 0.24s ease, opacity 0.18s ease;
}
.execution-flow-body.is-collapsed :deep(.pipeline-flow-shell) {
  transform: translateY(-8px);
  opacity: 0;
}

/* ===== Skeleton loading ===== */
.skeleton-page {
  padding: 0;
}

.skeleton-header {
  height: 48px;
  background: #f8fafc;
  border-bottom: 1px solid var(--border-subtle);
}

.skeleton-flow {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 24px;
  background: #fff;
  border-bottom: 1px solid var(--border-subtle);
}

.skeleton-node {
  width: 120px;
  height: 56px;
  border-radius: 10px;
  background: #e2e8f0;
  animation: skeleton-shimmer 1.5s ease-in-out infinite;
}

.skeleton-arrow {
  width: 24px;
  height: 2px;
  background: #e2e8f0;
}

.skeleton-tabs {
  display: flex;
  gap: 0;
  background: #1e1e2e;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}

.skeleton-tab {
  width: 100px;
  height: 36px;
  background: rgba(255, 255, 255, 0.03);
  animation: skeleton-shimmer 1.5s ease-in-out infinite;
}

.skeleton-tab:nth-child(2) { animation-delay: 0.2s; }
.skeleton-tab:nth-child(3) { animation-delay: 0.4s; }

.skeleton-terminal {
  flex: 1;
  padding: 16px;
  background: #1e1e2e;
}

.skeleton-line {
  height: 12px;
  margin-bottom: 8px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.06);
  animation: skeleton-shimmer 1.5s ease-in-out infinite;
}

.skeleton-line:nth-child(1) { width: 80%; animation-delay: 0s; }
.skeleton-line:nth-child(2) { width: 65%; animation-delay: 0.1s; }
.skeleton-line:nth-child(3) { width: 90%; animation-delay: 0.2s; }
.skeleton-line:nth-child(4) { width: 70%; animation-delay: 0.3s; }
.skeleton-line:nth-child(5) { width: 55%; animation-delay: 0.4s; }

@keyframes skeleton-shimmer {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 0.8; }
}

.skill-panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: #f8fafc;
}

.skill-panel-title {
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 700;
}

.skill-panel-subtitle {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 5px;
  color: var(--text-muted);
  font-size: 11px;
}

.skill-chip {
  display: inline-flex;
  align-items: center;
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 2px 7px;
  border: 1px solid rgba(44, 123, 229, 0.18);
  border-radius: 5px;
  background: rgba(44, 123, 229, 0.07);
  color: #225b9c;
  font-size: 11px;
  font-weight: 650;
}

.skill-chip.is-agent {
  border-color: rgba(249, 115, 22, 0.18);
  background: rgba(249, 115, 22, 0.08);
  color: #b45309;
}

.skill-panel-body {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.skill-empty {
  display: grid;
  place-content: center;
  min-height: 220px;
  gap: 10px;
  color: var(--text-muted);
  font-size: 13px;
  text-align: center;
}

.skill-empty.is-error {
  color: var(--accent-red);
}

.skill-agent-list {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
}

.skill-browser {
  display: grid;
  grid-template-columns: minmax(240px, 300px) minmax(0, 1fr);
  height: 100%;
  min-height: 0;
}

.skill-tree-pane {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  border-right: 1px solid var(--border-subtle);
  background: #f8fafc;
}

.skill-tree-title {
  padding: 10px 12px;
  border-bottom: 1px solid var(--border-subtle);
  color: var(--text-secondary);
  font-size: 11px;
  font-weight: 750;
}

.skill-tree {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 8px;
}

.skill-tree-row {
  display: grid;
  grid-template-columns: 14px auto minmax(0, 1fr);
  align-items: center;
  gap: 6px;
  width: 100%;
  min-width: 0;
  padding: 6px 8px 6px calc(8px + var(--tree-depth, 0) * 16px);
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 12px;
  text-align: left;
}

.skill-tree-row:hover {
  background: rgba(44, 123, 229, 0.07);
  color: var(--text-primary);
}

.skill-tree-row.active {
  background: rgba(44, 123, 229, 0.12);
  color: #225b9c;
}

.skill-tree-caret {
  color: var(--text-muted);
  font-size: 11px;
}

.skill-tree-icon {
  padding: 1px 4px;
  border-radius: 4px;
  background: rgba(15, 23, 42, 0.07);
  color: var(--text-muted);
  font-size: 8px;
  font-weight: 800;
  line-height: 1.4;
}

.skill-tree-row.is-directory .skill-tree-icon {
  background: rgba(249, 115, 22, 0.12);
  color: #b45309;
}

.skill-tree-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.skill-preview-pane {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  background: #fff;
}

.skill-preview-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--border-subtle);
  background: #fff;
}

.skill-preview-file {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-primary);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 12px;
  font-weight: 650;
}

.skill-preview-size {
  flex-shrink: 0;
  color: var(--text-muted);
  font-size: 11px;
}

.skill-markdown-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  max-width: 980px;
  padding: 18px 22px;
  color: #1f2937;
  font-size: 13px;
  line-height: 1.72;
}

.skill-markdown-body :deep(h1),
.skill-markdown-body :deep(h2),
.skill-markdown-body :deep(h3) {
  margin: 18px 0 8px;
  color: #111827;
  font-weight: 750;
  line-height: 1.3;
}

.skill-markdown-body :deep(h1) {
  font-size: 22px;
}

.skill-markdown-body :deep(h2) {
  font-size: 18px;
}

.skill-markdown-body :deep(h3) {
  font-size: 15px;
}

.skill-markdown-body :deep(p),
.skill-markdown-body :deep(ul),
.skill-markdown-body :deep(ol),
.skill-markdown-body :deep(pre),
.skill-markdown-body :deep(blockquote) {
  margin: 10px 0;
}

.skill-markdown-body :deep(ul),
.skill-markdown-body :deep(ol) {
  padding-left: 22px;
}

.skill-markdown-body :deep(code) {
  padding: 1px 4px;
  border-radius: 4px;
  background: #f1f5f9;
  color: #0f172a;
  font-size: 12px;
}

.skill-markdown-body :deep(pre) {
  overflow: auto;
  padding: 12px;
  border-radius: 6px;
  background: #0f172a;
}

.skill-markdown-body :deep(pre code) {
  padding: 0;
  background: transparent;
  color: #e5e7eb;
}

.skill-code-body,
.skill-text-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  margin: 0;
  padding: 18px 22px;
  background: #ffffff;
  color: #1f2937;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 13px;
  line-height: 1.68;
  white-space: pre;
  tab-size: 2;
}

.skill-code-body code {
  font-family: inherit;
}

.skill-code-body :deep(.hljs-comment),
.skill-code-body :deep(.hljs-quote) {
  color: #667085;
  font-style: italic;
}

.skill-code-body :deep(.hljs-keyword),
.skill-code-body :deep(.hljs-selector-tag),
.skill-code-body :deep(.hljs-built_in) {
  color: #7c3aed;
  font-weight: 700;
}

.skill-code-body :deep(.hljs-string),
.skill-code-body :deep(.hljs-attr),
.skill-code-body :deep(.hljs-symbol) {
  color: #047857;
}

.skill-code-body :deep(.hljs-number),
.skill-code-body :deep(.hljs-literal) {
  color: #c2410c;
}

.skill-code-body :deep(.hljs-title),
.skill-code-body :deep(.hljs-function),
.skill-code-body :deep(.hljs-name) {
  color: #0f66c2;
  font-weight: 650;
}

.skill-code-body :deep(.hljs-variable),
.skill-code-body :deep(.hljs-template-variable) {
  color: #b45309;
}

.skill-code-body :deep(.hljs-meta) {
  color: #0369a1;
}

.skill-text-body {
  white-space: pre-wrap;
}

.kill-inline-btn {
  background: rgba(239, 68, 68, 0.15);
  color: #ef4444;
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: 4px;
  padding: 1px 8px;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  line-height: 1.4;
}

.kill-inline-btn:hover {
  background: rgba(239, 68, 68, 0.25);
  border-color: rgba(239, 68, 68, 0.5);
}

</style>
