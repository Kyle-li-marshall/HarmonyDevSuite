<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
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
import { getTask, cancelTask, resumeTaskFromFailed, killTaskProcess, getTaskProcesses, getTaskArtifacts, createArtifactUrl, getSkills, getSkillFiles, readSkillFile, getSubAgentFiles, readSubAgentFile } from '../api'
import axios from 'axios'
import { usePipelineStream } from '../composables/usePipelineStream'
import type { TaskExecution, NodeStatus, TaskArtifact, PipelineNode } from '../types'
import PipelineFlow from '../components/PipelineFlow.vue'
import StdoutTerminal from '../components/StdoutTerminal.vue'
import ProcessMonitorPanel from '../components/ProcessMonitorPanel.vue'
import TestIntentsDialog from '../components/TestIntentsDialog.vue'
import TestExecutionDialog from '../components/TestExecutionDialog.vue'
import TestReportDialog from '../components/TestReportDialog.vue'
import DeviceScreencastPanel from '../components/DeviceScreencastPanel.vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown, ArrowUp } from '@element-plus/icons-vue'

const { t, te } = useI18n()
const route = useRoute()
const router = useRouter()
const taskIdRef = computed(() => route.params.taskId as string)
const task = ref<TaskExecution | null>(null)
const activeNodeId = ref<string | null>(null)
const autoScroll = ref(true)

function scenarioNameByObj(s: any): string {
  if (!s) return ''
  if (s.scenario_id) return t(`scenarioData.${s.scenario_id}.name`, s.scenario_name || '')
  return s.scenario_name || s.id || ''
}

function nodeName(node: any): string {
  if (!node?.id) return ''
  const key = `nodeData.${node.id}.name`
  if (te(key)) return t(key)
  return node?.name || node.id
}

const { stdoutLines, nodeStatuses, nodeDurations, loopRounds, migrateValidateRounds, connected, taskStatus, processes, directExecutionReady, connect, disconnect } = usePipelineStream(taskIdRef as any)

const processExpanded = ref(false)
const activeBottomTab = ref<'log' | 'skill' | 'artifact' | 'vibe'>('log')
const vibeCodingVisible = false
const expandedArtifactGroups = ref<Set<string>>(new Set())
const unreadLogCount = ref(0)
const sidebarCollapsed = ref(false)
const sidebarWidth = ref(420)
const SIDEBAR_MIN = 300
const SIDEBAR_MAX = 680
const isResizingSidebar = ref(false)
const hasRunningProcess = computed(() => processes.value.some(p => p.status === 'running'))
const canResumeFromFailed = computed(() => {
  if (liveStatus.value !== 'failed' && liveStatus.value !== 'cancelled') return false
  const resumable = new Set(['failed', 'pending', 'in_progress'])
  return !!task.value?.pipeline.nodes.some(node => resumable.has(node.status) || node.sub_nodes.some(subNode => resumable.has(subNode.status)))
})
const artifactsByNode = ref<Record<string, TaskArtifact[]>>({})
const artifactsLoading = ref(false)
const ARTIFACT_PREVIEW_LIMIT = 8
const artifactPreviewLoading = ref(false)
const artifactPreviewError = ref('')
const artifactPreviewKind = ref<'markdown' | 'json' | 'text' | 'frame' | 'image'>('text')
const artifactPreviewContent = ref('')
const artifactPreviewHtml = ref('')
const artifactPreviewUrl = ref('')
const selectedArtifactPath = ref<string | null>(null)
const artifactSidebarWidth = ref(360)
const artifactBrowserRef = ref<HTMLElement | null>(null)
const isResizingArtifactPane = ref(false)
const ARTIFACT_SIDEBAR_MIN = 260
const ARTIFACT_SIDEBAR_MAX = 620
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
const hasTestExecutionNode = computed(() => task.value?.pipeline.nodes.some(node => node.id === 'test-execution') || false)
const hasScenarioTestControls = computed(() => task.value?.scenario_id === 'intent-test' || hasTestDesignNode.value || hasTestExecutionNode.value)
const isTestDesignScenario = computed(() => task.value?.scenario_id === 'e2e-test-design')
const executionFlowHeight = computed(() => {
  const nodes = task.value?.pipeline.nodes || []
  if (nodes.some(node => node.loop_back_to)) return 'clamp(260px, 28vh, 340px)'
  if (nodes.length <= 2) return 'clamp(160px, 18vh, 210px)'
  if (nodes.some(node => node.depends_on?.length)) return 'clamp(230px, 25vh, 300px)'
  return 'clamp(190px, 22vh, 250px)'
})
const artifactFileTitle = computed(() => {
  if (!isTestDesignScenario.value) return t('pipelineRun.artifactTitleKmp')
  const nodeId = activeNodeId.value
  if (nodeId === 'feature-checklist-gen') return t('pipelineRun.artifactTitleChecklist')
  if (nodeId === 'testcase-gen') return t('pipelineRun.artifactTitleTestcase')
  return t('pipelineRun.artifactTitleDefault')
})
const artifactEmptyText = computed(() => isTestDesignScenario.value ? t('pipelineRun.artifactEmptyTest') : t('pipelineRun.artifactEmptyKmp'))

watch(directExecutionReady, (ready) => {
  if (ready) {
    showExecutionDialog.value = true
    ElMessage.success(t('testExecution.pipelineReady'))
  }
})

const liveStatus = computed<string>(() => {
  // Prefer WS status (real-time) when connected; fall back to REST status
  if (connected.value && taskStatus.value) return String(taskStatus.value)
  if (task.value?.status) return String(task.value.status)
  return 'created'
})

const currentRunningNodeId = computed(() => {
  if (!task.value) return null
  for (const node of task.value.pipeline.nodes) {
    const status = nodeStatuses.value[node.id] || node.status
    if (status === 'in_progress') return node.id
    if (node.is_loop) {
      for (const sn of node.sub_nodes) {
        const lr = loopRounds.value[node.id]
        const key = lr ? `${node.id}_round${lr.round}_${sn.id}` : sn.id
        if (nodeStatuses.value[key] === 'in_progress') return key
      }
    }
  }
  return null
})

const activeLogIsLive = computed(() => {
  if (!activeNodeId.value) return liveStatus.value === 'running'
  const activeStatus = nodeStatuses.value[activeNodeId.value]
    || task.value?.pipeline.nodes.find(node => node.id === activeNodeId.value)?.status
  return liveStatus.value === 'running' || activeStatus === 'in_progress'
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

// Sync WS node statuses back to task.value so the pipeline UI stays consistent
watch(nodeStatuses, (statuses) => {
  if (!task.value) return
  for (const node of task.value.pipeline.nodes) {
    if (statuses[node.id]) node.status = statuses[node.id] as NodeStatus
    if (node.sub_nodes) {
      for (const sn of node.sub_nodes) {
        if (statuses[sn.id]) sn.status = statuses[sn.id] as NodeStatus
      }
    }
  }
}, { deep: true })

// Auto-expand process monitor when a running process appears
watch(processes, (newProcs) => {
  if (newProcs.some(p => p.status === 'running') && !processExpanded.value) {
    processExpanded.value = true
  }
}, { deep: true })

let refreshTimer: ReturnType<typeof setInterval> | null = null

function selectNode(nodeId: string) { activeNodeId.value = nodeId }

function getStdoutForNode(nodeId: string): string[] {
  return stdoutLines.value[nodeId] || []
}

function findNodeById(nodeId: string | null): PipelineNode | null {
  if (!nodeId || !task.value) return null
  for (const node of task.value.pipeline.nodes) {
    if (node.id === nodeId) return node
    for (const subNode of node.sub_nodes || []) {
      const lr: { round: number; max_rounds: number } | undefined = loopRounds.value[node.id]
      const roundKey: string = lr ? `${node.id}_round${lr.round}_${subNode.id}` : subNode.id
      if (subNode.id === nodeId || roundKey === nodeId || nodeId.endsWith(`_${subNode.id}`)) return subNode
    }
  }
  return null
}

const activePipelineNode = computed(() => findNodeById(activeNodeId.value))

const activeSkillName = computed(() => activePipelineNode.value?.skill || '')
const activeSubagentName = computed(() => activePipelineNode.value?.subagent_type || '')
const activeResourceName = computed(() => activeSkillName.value || activeSubagentName.value || '')

const codingAgentDisplayNames: Record<string, string> = {
  'deveco-coder': 'deveco code',
}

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

const activeArtifacts = computed(() => {
  if (!activeNodeId.value) return []
  return artifactsByNode.value[activeNodeId.value] || []
})

const selectedArtifact = computed(() => {
  if (!selectedArtifactPath.value) return null
  return activeArtifacts.value.find(artifact => artifact.path === selectedArtifactPath.value) || null
})

const platformOrder: TaskArtifact['platform'][] = ['android', 'harmony', 'ios', 'common']

const platformLabels = computed<Record<TaskArtifact['platform'], string>>(() => ({
  android: 'Android',
  harmony: 'HarmonyOS',
  ios: 'iOS',
  common: t('pipelineRun.artifactTitleDefault'),
}))

function artifactPriority(artifact: TaskArtifact) {
  const name = artifact.name.toLowerCase()
  const path = artifact.path.toLowerCase()
  const label = artifact.label.toLowerCase()
  const text = `${name} ${path} ${label}`

  if (artifact.type === 'apk' || artifact.type === 'aab' || artifact.type === 'hap' || artifact.type === 'har' || artifact.type === 'ipa' || artifact.type === 'framework') return 0
  if (text.includes('final-report') || text.includes('validation-report') || text.includes('validation_gap_report') || text.includes('migration-report')) return 1
  if (text.includes('scope_binding') || text.includes('feature_scope_selection') || text.includes('feature_tree')) return 2
  if (text.includes('prd') || text.includes('plan') || text.includes('design') || text.includes('verification')) return 3
  if (text.includes('ui_tree') || text.includes('ui_parity') || text.includes('logic_behavior')) return 4
  if (artifact.is_current) return 5
  return 6
}

const groupedArtifacts = computed(() => {
  return platformOrder
    .map(platform => {
      const artifacts = activeArtifacts.value
        .filter(artifact => artifact.platform === platform)
        .sort((a, b) => artifactPriority(a) - artifactPriority(b) || Number(b.is_current) - Number(a.is_current) || b.modified_at - a.modified_at)
      const key = `${activeNodeId.value || 'none'}:${platform}`
      const expanded = expandedArtifactGroups.value.has(key)
      return {
        key,
        platform,
        label: platformLabels.value[platform],
        artifacts,
        visibleArtifacts: expanded ? artifacts : artifacts.slice(0, ARTIFACT_PREVIEW_LIMIT),
        hiddenCount: Math.max(0, artifacts.length - ARTIFACT_PREVIEW_LIMIT),
        expanded,
      }
    })
    .filter(group => group.artifacts.length > 0)
})

function toggleArtifactGroup(key: string) {
  const next = new Set(expandedArtifactGroups.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedArtifactGroups.value = next
}

function artifactUrl(path: string) {
  if (!task.value) return '#'
  return createArtifactUrl(task.value.id, path)
}

const artifactBrowserStyle = computed(() => ({
  '--artifact-sidebar-width': `${artifactSidebarWidth.value}px`,
}))

function clampArtifactSidebarWidth(width: number) {
  const browserWidth = artifactBrowserRef.value?.clientWidth || 0
  const responsiveMax = browserWidth ? Math.min(ARTIFACT_SIDEBAR_MAX, Math.max(ARTIFACT_SIDEBAR_MIN, browserWidth - 360)) : ARTIFACT_SIDEBAR_MAX
  return Math.min(Math.max(width, ARTIFACT_SIDEBAR_MIN), responsiveMax)
}

function handleArtifactPaneResizeMove(event: MouseEvent) {
  if (!isResizingArtifactPane.value || !artifactBrowserRef.value) return
  const bounds = artifactBrowserRef.value.getBoundingClientRect()
  artifactSidebarWidth.value = clampArtifactSidebarWidth(event.clientX - bounds.left)
}

function stopArtifactPaneResize() {
  if (!isResizingArtifactPane.value) return
  isResizingArtifactPane.value = false
  window.removeEventListener('mousemove', handleArtifactPaneResizeMove)
  window.removeEventListener('mouseup', stopArtifactPaneResize)
}

function startArtifactPaneResize(event: MouseEvent) {
  event.preventDefault()
  isResizingArtifactPane.value = true
  window.addEventListener('mousemove', handleArtifactPaneResizeMove)
  window.addEventListener('mouseup', stopArtifactPaneResize)
}

function isArtifactPreviewable(artifact: TaskArtifact) {
  if (artifact.is_directory) return false
  const name = artifact.name.toLowerCase()
  if (artifact.type === 'image') return true
  if (artifact.is_text || artifact.type === 'data' || artifact.type === 'report') return true
  return name.endsWith('.pdf') || name.endsWith('.html') || name.endsWith('.htm') || /\.(png|jpe?g|webp)$/i.test(name)
}

function artifactOriginLabel(artifact: TaskArtifact) {
  return artifact.is_current ? t('pipelineRun.artifactOriginCurrent') : t('pipelineRun.artifactOriginHistory')
}

function artifactTypeLabel(artifact: TaskArtifact) {
  const labels: Record<TaskArtifact['type'], string> = {
    apk: 'APK',
    aab: 'AAB',
    hap: 'HAP',
    har: 'HAR',
    ipa: 'IPA',
    so: 'SO',
    klib: 'KLIB',
    framework: 'FRAMEWORK',
    text: 'TEXT',
    data: 'DATA',
    report: 'REPORT',
    image: 'IMAGE',
    file: 'FILE',
  }
  return labels[artifact.type] || 'FILE'
}

function formatSize(size: number) {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

watch(() => activeArtifacts.value.map(artifact => artifact.path).join('|'), () => {
  if (!activeArtifacts.value.length) {
    selectedArtifactPath.value = null
    artifactPreviewContent.value = ''
    artifactPreviewHtml.value = ''
    artifactPreviewUrl.value = ''
    artifactPreviewError.value = ''
    return
  }
  if (!selectedArtifact.value) {
    selectArtifact(activeArtifacts.value[0])
  }
})

async function refreshArtifacts() {
  if (!task.value || artifactsLoading.value) return
  artifactsLoading.value = true
  try {
    const res = await getTaskArtifacts(task.value.id)
    artifactsByNode.value = res.data.artifacts || {}
  } catch (e) {
    console.error(e)
  } finally {
    artifactsLoading.value = false
  }
}

async function loadArtifactPreview(artifact: TaskArtifact) {
  if (!task.value) return
  artifactPreviewLoading.value = true
  artifactPreviewError.value = ''
  artifactPreviewContent.value = ''
  artifactPreviewHtml.value = ''
  artifactPreviewUrl.value = artifactUrl(artifact.path)

  if (!isArtifactPreviewable(artifact)) {
    artifactPreviewKind.value = 'text'
    artifactPreviewLoading.value = false
    return
  }

  const lowerName = artifact.name.toLowerCase()
  if (artifact.type === 'image' || /\.(png|jpe?g|webp)$/i.test(lowerName)) {
    artifactPreviewKind.value = 'image'
    artifactPreviewLoading.value = false
    return
  }

  if (lowerName.endsWith('.pdf') || lowerName.endsWith('.html') || lowerName.endsWith('.htm')) {
    artifactPreviewKind.value = 'frame'
    artifactPreviewLoading.value = false
    return
  }

  artifactPreviewKind.value = 'text'
  try {
    const res = await fetch(artifactPreviewUrl.value)
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const text = await res.text()
    if (lowerName.endsWith('.md') || lowerName.endsWith('.markdown')) {
      artifactPreviewKind.value = 'markdown'
      artifactPreviewContent.value = text
      artifactPreviewHtml.value = markdownRenderer.render(text)
    } else if (lowerName.endsWith('.json') || lowerName.endsWith('.json5')) {
      artifactPreviewKind.value = 'json'
      try {
        const formatted = JSON.stringify(JSON.parse(text), null, 2)
        artifactPreviewContent.value = formatted
        artifactPreviewHtml.value = hljs.highlight(formatted, { language: 'json' }).value
      } catch {
        artifactPreviewContent.value = text
        artifactPreviewHtml.value = hljs.highlight(text, { language: 'json' }).value
      }
    } else {
      artifactPreviewKind.value = 'text'
      artifactPreviewContent.value = text
    }
  } catch (e: any) {
    artifactPreviewError.value = e?.message || t('pipelineRun.previewFailed')
  } finally {
    artifactPreviewLoading.value = false
  }
}

async function selectArtifact(artifact: TaskArtifact) {
  selectedArtifactPath.value = artifact.path
  await loadArtifactPreview(artifact)
}

function openArtifactTab() {
  activeBottomTab.value = 'artifact'
  if (!selectedArtifact.value && activeArtifacts.value.length > 0) {
    selectArtifact(activeArtifacts.value[0])
  }
}

// ── Vibe Coding (opencode web embed) ──
const VIBE_PORT = 21300
const vibeStarting = ref(false)
const vibeReady = ref(false)
const vibeError = ref('')
const vibeActualPort = ref(VIBE_PORT)
const vibeWebUrl = computed(() => `http://127.0.0.1:${vibeActualPort.value}`)
const vibeTargetPath = computed(() => task.value?.target_project_path || task.value?.android_project_path || '')
const vibeAgentLabel = computed(() => ({
  opencode: 'OpenCode',
  jiuwenswarm: 'JiuwenSwarm',
  'deveco-coder': 'DevEco Coder',
}[task.value?.coding_agent_type || 'opencode']))

function openVibeTab() {
  activeBottomTab.value = 'vibe'
  if (!vibeReady.value && !vibeStarting.value && vibeTargetPath.value) {
    startVibeCoding()
  }
}

async function startVibeCoding() {
  if (vibeStarting.value || vibeReady.value) return
  vibeStarting.value = true
  vibeError.value = ''
  try {
    const res = await axios.post(`/api/tasks/${task.value!.id}/vibe-coding/start`, {
      port: VIBE_PORT,
      target_path: vibeTargetPath.value,
    })
    if (res.data.status === 'ok') {
      vibeActualPort.value = res.data.port || VIBE_PORT
      vibeReady.value = true
    } else {
      vibeError.value = res.data.detail || '启动失败'
    }
  } catch (e: any) {
    vibeError.value = e?.response?.data?.detail || e?.message || '启动失败'
  } finally {
    vibeStarting.value = false
  }
}

onUnmounted(() => {
  if (vibeReady.value && task.value) {
    axios.post(`/api/tasks/${task.value.id}/vibe-coding/stop`, {}).catch(() => {})
  }
})

function refreshTask() {
  if (!task.value) return
  getTask(task.value.id).then(res => {
    task.value = res.data
    refreshArtifacts()
  })
}

onMounted(async () => {
  const id = route.params.taskId as string
  try {
    const res = await getTask(id)
    task.value = res.data

    // Restore historical stdout lines from REST data (only for live/running tasks)
    // For completed tasks, StdoutTerminal uses pagination API directly
    if (liveStatus.value === 'running' || liveStatus.value === 'created') {
      for (const node of task.value.pipeline.nodes) {
        if (node.stdout_lines && node.stdout_lines.length > 0) {
          stdoutLines.value[node.id] = [...node.stdout_lines]
        }
        if (node.sub_nodes) {
          for (const sn of node.sub_nodes) {
            if (sn.stdout_lines && sn.stdout_lines.length > 0) {
              stdoutLines.value[sn.id] = [...sn.stdout_lines]
            }
          }
        }
      }
    }

    const runningNode = task.value.pipeline.nodes.find(n => n.status === 'in_progress')
    if (runningNode) activeNodeId.value = runningNode.id
    else {
      const lastCompletedIdx = task.value.pipeline.nodes.reduce((acc, n, i) => n.status === 'completed' ? i : acc, -1)
      if (lastCompletedIdx >= 0 && lastCompletedIdx + 1 < task.value.pipeline.nodes.length)
        activeNodeId.value = task.value.pipeline.nodes[lastCompletedIdx + 1].id
      else if (task.value.pipeline.nodes.length > 0)
        activeNodeId.value = task.value.pipeline.nodes[0].id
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
    refreshTimer = setInterval(refreshTask, 3000)
  } catch (e) {
    ElMessage.error(t('pipeline.taskNotFound'))
    router.push({ name: 'dashboard' })
  }
})

onUnmounted(() => {
  disconnect()
  stopArtifactPaneResize()
  stopSidebarResize()
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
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

// --- Sidebar helpers ---
function handleSidebarResizeMove(event: MouseEvent) {
  if (!isResizingSidebar.value) return
  const delta = -event.movementX
  sidebarWidth.value = Math.min(Math.max(sidebarWidth.value + delta, SIDEBAR_MIN), SIDEBAR_MAX)
}

function stopSidebarResize() {
  if (!isResizingSidebar.value) return
  isResizingSidebar.value = false
  window.removeEventListener('mousemove', handleSidebarResizeMove)
  window.removeEventListener('mouseup', stopSidebarResize)
}

function startSidebarResize(event: MouseEvent) {
  event.preventDefault()
  isResizingSidebar.value = true
  window.addEventListener('mousemove', handleSidebarResizeMove)
  window.addEventListener('mouseup', stopSidebarResize)
}

// Reset unread log badge when switching to log tab
watch(activeBottomTab, (tab) => {
  if (tab === 'log') unreadLogCount.value = 0
})

// Track new log lines when not on log tab
watch(stdoutLines, () => {
  if (activeBottomTab.value !== 'log') {
    unreadLogCount.value++
  }
}, { deep: true })
</script>

<template>
  <div class="pipeline-run-page flex flex-col min-h-0" v-if="task">
    <header class="page-header" :class="{ 'is-running': connected && liveStatus === 'running' }">
      <div class="header-left flex items-center gap-3">
        <h3 class="text-[15px] font-semibold text-[var(--text-primary)] truncate">{{ scenarioNameByObj(task) }}</h3>
        <span :style="{ backgroundColor: statusBadgeStyle.bg, color: statusBadgeStyle.text }"
          class="px-2.5 py-0.5 rounded-[6px] text-[11px] font-medium flex-shrink-0">{{ statusLabel }}</span>
        <span class="text-[11px] text-[var(--text-muted)] font-mono hidden lg:inline">{{ task.id }}</span>
        <span v-if="connected && liveStatus === 'running'" class="live-badge flex-shrink-0">
          <span class="live-dot"></span>{{ t('common.live') }}
        </span>
        <span v-else-if="!connected && liveStatus === 'running'" class="text-[11px] text-[var(--accent-orange)] flex-shrink-0">
          {{ t('common.reconnecting') }}
        </span>
        <span v-else class="text-[11px] text-[var(--text-muted)] flex-shrink-0">{{ t('common.offline') }}</span>
      </div>
      <div class="header-right min-w-0 overflow-x-auto">
        <el-button class="header-refresh-button" size="small" text @click="refreshTask" :title="t('common.refresh')">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M11.5 7a4.5 4.5 0 1 1-1.32-3.18M11.5 2v3h-3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </el-button>
        <div v-if="hasScenarioTestControls" class="header-view-actions flex-shrink-0">
          <el-button size="small" @click="showIntentsDialog = true">{{ t('pipelineRun.testCases') }}</el-button>
          <el-button size="small" @click="showReportDialog = true">{{ t('testReport.title') }}</el-button>
          <el-button
            v-if="hasTestExecutionNode"
            size="small"
            type="primary"
            @click="showExecutionDialog = true"
          >
            {{ t('testExecution.title') }}
          </el-button>
        </div>
        <!-- Primary state-driven actions -->
        <el-button
          v-if="canResumeFromFailed"
          size="small"
          type="primary"
          :loading="resumingFromFailed"
          @click="handleResumeFromFailed"
        >
          {{ t('pipelineRun.fromFailedResume') }}
        </el-button>
        <div v-if="liveStatus === 'running' || liveStatus === 'created'" class="header-danger-zone">
          <el-button size="small" type="danger" plain @click="handleCancel">{{ t('common.cancel') }}</el-button>
        </div>
      </div>
    </header>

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
          :loop-rounds="loopRounds"
          :migrate-validate-rounds="migrateValidateRounds"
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

    <!-- Bottom section with tabs: Log Output | Artifacts -->
    <section class="pipeline-workspace flex flex-row min-h-0" style="height: 100vh;">
      <div class="flex-1 flex flex-col min-w-0">
        <!-- Tab bar -->
        <div class="flex items-center justify-between bg-[#1e1e2e] border-b border-white/5">
          <div class="flex">
            <button
              class="tab-btn px-4 py-2 text-[12px] font-medium transition-colors border-b-2"
              :class="activeBottomTab === 'log'
                ? 'text-[#00d2ff] border-[#00d2ff]'
                : 'text-white/40 border-transparent hover:text-white/70'"
              @click="activeBottomTab = 'log'"
            >
              {{ t('pipelineRun.logOutput') }}
              <span v-if="unreadLogCount > 0 && activeBottomTab !== 'log'" class="tab-badge">{{ unreadLogCount > 99 ? '99+' : unreadLogCount }}</span>
            </button>
            <button
              class="tab-btn px-4 py-2 text-[12px] font-medium transition-colors border-b-2"
              :class="activeBottomTab === 'skill'
                ? 'text-[#00d2ff] border-[#00d2ff]'
                : 'text-white/40 border-transparent hover:text-white/70'"
              @click="activeBottomTab = 'skill'"
            >
              {{ t('pipelineRun.skills') }}
            </button>
            <button
              class="tab-btn px-4 py-2 text-[12px] font-medium transition-colors border-b-2"
              :class="activeBottomTab === 'artifact'
                ? 'text-[#00d2ff] border-[#00d2ff]'
                : 'text-white/40 border-transparent hover:text-white/70'"
              @click="openArtifactTab"
            >
              {{ t('pipelineRun.artifacts') }}
            </button>
            <button
              v-if="vibeCodingVisible"
              class="tab-btn px-4 py-2 text-[12px] font-medium transition-colors border-b-2 flex items-center gap-1.5"
              :class="activeBottomTab === 'vibe'
                ? 'text-[#00d2ff] border-[#00d2ff]'
                : 'text-white/40 border-transparent hover:text-white/70'"
              @click="openVibeTab"
            >
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2v6m0 8v6M2 12h6m8 0h6M4.93 4.93l4.24 4.24m5.66 5.66l4.24 4.24M4.93 19.07l4.24-4.24m5.66-5.66l4.24-4.24"/></svg>
              Vibe Coding
            </button>
          </div>
          <div class="flex items-center gap-3 pr-4">
            <!-- Log controls (only visible on log tab) -->
            <template v-if="activeBottomTab === 'log'">
              <span v-if="activeNodeId" class="font-mono text-[#00d2ff] text-[12px]">{{ activeNodeId }}</span>
              <span v-else class="text-white/30 text-[12px]">{{ t('pipeline.selectNode') }}</span>
              <label class="flex items-center gap-1.5 cursor-pointer text-white/60 hover:text-white/80 transition-colors">
                <input type="checkbox" v-model="autoScroll" class="accent-[#4f6ef]" /> {{ t('pipeline.autoScroll') }}
              </label>
            </template>
          </div>
        </div>

        <!-- Tab content: Log -->
        <div v-show="activeBottomTab === 'log'" class="flex-1 flex" style="min-height: 0;">
          <StdoutTerminal
            :lines="getStdoutForNode(activeNodeId || '')"
            :auto-scroll="autoScroll"
            :node-id="activeNodeId || ''"
            :task-id="task.id"
            :is-live="activeLogIsLive"
            class="flex-1"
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
        <div v-show="activeBottomTab === 'artifact'" class="flex-1 overflow-hidden bg-white flex flex-col">
          <div
            ref="artifactBrowserRef"
            class="artifact-browser"
            :class="{ 'is-resizing': isResizingArtifactPane }"
            :style="artifactBrowserStyle"
          >
            <aside class="artifact-file-pane">
              <div class="artifact-file-header">
                <div>
                  <div class="artifact-file-title">{{ artifactFileTitle }}</div>
                  <div v-if="activeNodeId" class="artifact-file-node">{{ activeNodeId }}</div>
                </div>
                <el-button size="small" text :loading="artifactsLoading" @click="refreshArtifacts">{{ t('pipelineRun.refresh') }}</el-button>
              </div>
              <div v-if="groupedArtifacts.length" class="artifact-tree">
                <div v-for="group in groupedArtifacts" :key="group.platform" class="artifact-tree-group">
                  <div class="artifact-tree-group-title">
                    <span>{{ group.label }}</span>
                    <span>{{ group.artifacts.length }}</span>
                  </div>
                  <button
                    v-for="artifact in group.visibleArtifacts"
                    :key="artifact.path"
                    type="button"
                    class="artifact-file-row"
                    :class="{ active: selectedArtifactPath === artifact.path }"
                    @click="selectArtifact(artifact)"
                  >
                    <span class="artifact-file-kind">{{ artifactTypeLabel(artifact) }}</span>
                    <span
                      class="artifact-file-origin"
                      :class="{ 'is-existing': !artifact.is_current }"
                    >{{ artifactOriginLabel(artifact) }}</span>
                    <span class="artifact-file-main">
                      <span class="artifact-file-name" :title="artifact.name">{{ artifact.name }}</span>
                      <span class="artifact-file-path" :title="artifact.path">{{ artifact.label }} · {{ artifact.path }}</span>
                    </span>
                    <span class="artifact-file-size">{{ artifact.is_directory ? t('pipelineRun.artifactDirLabel') : formatSize(artifact.size) }}</span>
                  </button>
                  <button
                    v-if="group.hiddenCount"
                    type="button"
                    class="artifact-more"
                    @click="toggleArtifactGroup(group.key)"
                  >
                    {{ group.expanded ? t('pipelineRun.artifactCollapse') : t('pipelineRun.artifactShowMore', { count: group.hiddenCount }) }}
                  </button>
                </div>
              </div>
              <div v-else class="artifact-empty">{{ artifactEmptyText }}</div>
            </aside>
            <div
              class="artifact-pane-resizer"
              role="separator"
              aria-orientation="vertical"
              :title="t('pipelineRun.artifactResizeHint')"
              @mousedown="startArtifactPaneResize"
            ></div>
            <section class="artifact-preview-pane">
              <div v-if="selectedArtifact" class="artifact-preview-toolbar">
                <div class="artifact-preview-meta">
                  <div class="artifact-preview-name" :title="selectedArtifact.path">{{ selectedArtifact.name }}</div>
                  <div class="artifact-preview-sub">
                    <span>{{ artifactTypeLabel(selectedArtifact) }}</span>
                    <span>{{ selectedArtifact.is_directory ? t('pipelineRun.artifactDirLabel') : formatSize(selectedArtifact.size) }}</span>
                    <span>{{ artifactOriginLabel(selectedArtifact) }}</span>
                  </div>
                </div>
                <div class="artifact-preview-actions">
                  <a
                    v-if="!selectedArtifact.is_directory"
                    class="artifact-download-btn"
                    :href="artifactUrl(selectedArtifact.path)"
                    :download="selectedArtifact.name"
                  >{{ t('pipelineRun.artifactDownload') }}</a>
                  <a
                    class="artifact-open-btn"
                    :href="artifactUrl(selectedArtifact.path)"
                    target="_blank"
                  >{{ t('pipelineRun.artifactOpenNew') }}</a>
                </div>
              </div>
              <div v-if="!selectedArtifact" class="artifact-preview-placeholder">{{ t('pipelineRun.artifactSelectFileHint') }}</div>
              <div v-else-if="artifactPreviewLoading" class="artifact-preview-placeholder">{{ t('pipelineRun.loadingHint') }}</div>
              <div v-else-if="artifactPreviewError" class="artifact-preview-placeholder is-error">{{ artifactPreviewError }}</div>
              <iframe
                v-else-if="isArtifactPreviewable(selectedArtifact) && artifactPreviewKind === 'frame'"
                class="artifact-inline-frame"
                :src="artifactPreviewUrl"
              ></iframe>
              <div
                v-else-if="isArtifactPreviewable(selectedArtifact) && artifactPreviewKind === 'image'"
                class="artifact-image-stage"
              >
                <img class="artifact-inline-image" :src="artifactPreviewUrl" :alt="selectedArtifact.name" />
              </div>
              <article
                v-else-if="isArtifactPreviewable(selectedArtifact) && artifactPreviewKind === 'markdown'"
                class="artifact-markdown-body"
                v-html="artifactPreviewHtml"
              ></article>
              <pre
                v-else-if="isArtifactPreviewable(selectedArtifact) && artifactPreviewKind === 'json'"
                class="artifact-json-body"
              ><code v-html="artifactPreviewHtml"></code></pre>
              <pre
                v-else-if="isArtifactPreviewable(selectedArtifact)"
                class="artifact-inline-text"
              >{{ artifactPreviewContent }}</pre>
              <div v-else class="artifact-preview-placeholder">
                <div class="artifact-binary-title">{{ t('pipelineRun.artifactBinaryTitle') }}</div>
                <div class="artifact-binary-desc">{{ t('pipelineRun.artifactBinaryDesc') }}</div>
              </div>
            </section>
          </div>
        </div>

        <!-- Tab content: Vibe Coding (opencode web embedded) -->
        <div v-if="vibeCodingVisible" v-show="activeBottomTab === 'vibe'" class="flex-1 flex flex-col overflow-hidden bg-[#1a1a2e]">
          <!-- Vibe Coding toolbar -->
          <div class="flex items-center justify-between px-3 py-1.5 bg-[#1e1e2e] border-b border-white/5">
            <div class="flex items-center gap-2">
              <span class="text-white/60 text-[11px]">Agent:</span>
              <span class="text-[#00d2ff] text-[11px] font-medium">{{ vibeAgentLabel }}</span>
              <span class="text-white/20 text-[11px]">|</span>
              <span class="text-white/60 text-[11px]">Target:</span>
              <span class="text-white/80 text-[11px] font-mono truncate max-w-[300px]">{{ vibeTargetPath }}</span>
            </div>
            <div class="flex items-center gap-2">
              <span v-if="vibeStarting" class="text-amber-400 text-[11px] flex items-center gap-1">
                <svg class="animate-spin" width="11" height="11" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="3" opacity="0.3"/><path d="M12 2a10 10 0 0 1 10 10" stroke="currentColor" stroke-width="3" stroke-linecap="round"/></svg>
                启动中...
              </span>
              <span v-else-if="vibeReady" class="text-green-400 text-[11px]">已连接</span>
              <span v-else-if="vibeError" class="text-red-400 text-[11px]">{{ vibeError }}</span>
              <button
                v-if="!vibeReady && !vibeStarting"
                class="px-2.5 py-1 text-[11px] rounded bg-[#00d2ff]/20 text-[#00d2ff] hover:bg-[#00d2ff]/30 transition-colors"
                @click="startVibeCoding"
              >
                启动 Vibe Coding
              </button>
              <a
                v-if="vibeReady"
                :href="vibeWebUrl"
                target="_blank"
                class="px-2.5 py-1 text-[11px] rounded bg-white/10 text-white/70 hover:bg-white/20 transition-colors"
              >
                新窗口打开
              </a>
            </div>
          </div>
          <!-- iframe container -->
          <div class="flex-1 relative">
            <!-- Error state -->
            <div v-if="vibeError" class="absolute inset-0 flex flex-col items-center justify-center text-white/40 px-8">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" class="mb-4 text-red-400/60"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
              <p class="text-sm mb-2 text-red-400/80">Vibe Coding 暂不可用</p>
              <p class="text-xs text-white/30 mb-4 text-center max-w-md">{{ vibeError }}</p>
              <div class="flex gap-2">
                <button
                  class="px-3 py-1.5 text-[11px] rounded bg-[#00d2ff]/20 text-[#00d2ff] hover:bg-[#00d2ff]/30 transition-colors"
                  @click="startVibeCoding"
                >
                  重试
                </button>
                <a
                  v-if="task.coding_agent_type === 'opencode'"
                  href="https://opencode.ai/docs/desktop"
                  target="_blank"
                  class="px-3 py-1.5 text-[11px] rounded bg-white/10 text-white/60 hover:bg-white/20 transition-colors"
                >
                  下载桌面版
                </a>
              </div>
            </div>
            <!-- Default placeholder -->
            <div v-else-if="!vibeReady" class="absolute inset-0 flex flex-col items-center justify-center text-white/30">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" class="mb-3"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>
              <p class="text-sm mb-1">Vibe Coding</p>
              <p class="text-xs text-white/20">点击"启动 Vibe Coding"开始交互式编码</p>
            </div>
            <iframe
              v-if="vibeReady"
              :src="vibeWebUrl"
              class="w-full h-full border-0"
              allow="clipboard-read; clipboard-write; fullscreen"
            ></iframe>
          </div>
        </div>
      </div>

      <!-- Right sidebar: collapsible + resizable -->
      <div
        v-if="hasScenarioTestControls && !sidebarCollapsed"
        class="sidebar-container border-l border-[var(--border-subtle)] bg-white flex flex-col flex-shrink-0 overflow-hidden relative"
        :style="{ width: sidebarWidth + 'px' }"
      >
        <DeviceScreencastPanel
          class="flex-1 min-h-0"
        />
        <!-- Sidebar resize handle -->
        <div
          class="sidebar-resizer"
          @mousedown="startSidebarResize"
        ></div>
      </div>
      <!-- Collapsed sidebar rail -->
      <div
        v-if="hasScenarioTestControls && sidebarCollapsed"
        class="sidebar-collapsed-rail border-l border-[var(--border-subtle)] flex flex-col items-center py-2 gap-3 flex-shrink-0"
        @click="sidebarCollapsed = false"
      >
        <button class="sidebar-rail-btn" :title="t('pipelineRun.sidebarExpand')">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M5 3l5 5-5 5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </button>
        <span class="sidebar-rail-icon">📋</span>
      </div>
      <!-- Collapse button (visible when sidebar is expanded) -->
      <button
        v-if="hasScenarioTestControls && !sidebarCollapsed"
        class="sidebar-collapse-btn"
        :title="t('pipelineRun.sidebarCollapse')"
        @click="sidebarCollapsed = true"
      >
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M9 3L4 7l5 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </button>
    </section>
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

.pipeline-workspace {
  min-height: 600px;
  position: relative;
}

/* ===== Header ===== */
.page-header {
  background: #fff;
  border-bottom: 1px solid var(--border-subtle);
  padding: 0 24px;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  position: relative;
  flex-shrink: 0;
}

.page-header.is-running::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 2px;
  background: linear-gradient(90deg,
    transparent 0%,
    var(--accent-cyan) 25%,
    var(--accent-green) 50%,
    var(--accent-cyan) 75%,
    transparent 100%);
  background-size: 200% 100%;
  animation: header-flow 3s linear infinite;
}

@keyframes header-flow {
  0% { background-position: 100% 0; }
  100% { background-position: -100% 0; }
}

/* ===== LIVE badge ===== */
.live-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border-radius: 10px;
  background: rgba(52, 199, 89, 0.12);
  color: var(--accent-green);
  font-size: 11px;
  font-weight: 600;
  position: relative;
}

.live-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent-green);
  animation: live-pulse 2s ease-in-out infinite;
}

@keyframes live-pulse {
  0% { box-shadow: 0 0 0 0 rgba(52, 199, 89, 0.5); }
  70% { box-shadow: 0 0 0 7px rgba(52, 199, 89, 0); }
  100% { box-shadow: 0 0 0 0 rgba(52, 199, 89, 0); }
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

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
  scrollbar-width: none;
}
.header-right::-webkit-scrollbar { display: none; }
.header-right :deep(.el-button + .el-button) { margin-left: 0; }
.header-refresh-button {
  flex: 0 0 30px;
  width: 30px;
  height: 30px;
  padding: 0;
  border-radius: 8px;
}
.header-view-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 3px;
  white-space: nowrap;
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  background: #f7f8fa;
}
.header-view-actions :deep(.el-button) {
  height: 28px;
  padding: 0 14px;
  border-radius: 7px;
}
.header-danger-zone {
  display: flex;
  align-items: center;
  padding-left: 12px;
  border-left: 1px solid var(--border-subtle);
}
.header-danger-zone :deep(.el-button) {
  height: 30px;
  padding: 0 14px;
  border-radius: 8px;
}

/* ===== Tab badges ===== */
.tab-btn {
  position: relative;
}

.tab-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  margin-left: 6px;
  border-radius: 8px;
  background: rgba(239, 68, 68, 0.85);
  color: #fff;
  font-size: 9px;
  font-weight: 700;
  line-height: 1;
}

/* ===== Sidebar collapse/resizer ===== */
.sidebar-resizer {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  cursor: col-resize;
  background: transparent;
  transition: background 0.15s;
  z-index: 10;
}

.sidebar-resizer:hover {
  background: var(--accent-blue);
}

.sidebar-collapsed-rail {
  width: 32px;
  background: #f8fafc;
  cursor: pointer;
}

.sidebar-rail-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.15s;
}

.sidebar-rail-btn:hover {
  background: rgba(79, 110, 247, 0.08);
  color: var(--accent-blue);
}

.sidebar-rail-icon {
  font-size: 16px;
}

.sidebar-collapse-btn {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  right: -12px;
  z-index: 20;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 40px;
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  background: #fff;
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.15s;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
}

.sidebar-collapse-btn:hover {
  color: var(--accent-blue);
  border-color: var(--accent-blue);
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

.artifact-platforms {
  display: grid;
  gap: 10px;
  max-height: 210px;
  overflow: auto;
}

.artifact-platform {
  display: grid;
  gap: 6px;
}

.artifact-platform-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: var(--text-secondary);
  font-size: 11px;
  font-weight: 700;
}

.artifact-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 8px;
}

.artifact-item {
  display: grid;
  grid-template-columns: auto 1fr auto auto;
  grid-template-areas:
    "kind name origin action"
    "kind path path size";
  gap: 3px 8px;
  align-items: center;
  min-width: 0;
  padding: 8px;
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  background: var(--bg-page);
  text-decoration: none;
  color: inherit;
}

.artifact-item:hover {
  border-color: rgba(59, 130, 246, 0.35);
  background: rgba(59, 130, 246, 0.04);
}

.artifact-kind {
  grid-area: kind;
  align-self: start;
  padding: 2px 5px;
  border-radius: 4px;
  background: rgba(15, 23, 42, 0.08);
  color: var(--text-secondary);
  font-size: 10px;
  font-weight: 700;
  line-height: 1.4;
}

.artifact-name {
  grid-area: name;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
}

.artifact-path {
  grid-area: path;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-muted);
  font-size: 11px;
}

.artifact-size {
  grid-area: size;
  justify-self: end;
  color: var(--text-muted);
  font-size: 11px;
}

.artifact-origin {
  grid-area: origin;
  justify-self: end;
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(16, 185, 129, 0.12);
  color: #047857;
  font-size: 10px;
  font-weight: 700;
  line-height: 1.4;
}

.artifact-origin.is-existing {
  background: rgba(100, 116, 139, 0.12);
  color: #64748b;
}

.artifact-action {
  grid-area: action;
  justify-self: end;
  color: var(--accent-blue);
  font-size: 11px;
  font-weight: 600;
}

.artifact-browser {
  display: grid;
  grid-template-columns: minmax(260px, var(--artifact-sidebar-width, 360px)) 8px minmax(0, 1fr);
  min-height: 0;
  height: 100%;
  overflow: hidden;
}

.artifact-browser.is-resizing {
  cursor: col-resize;
  user-select: none;
}

.artifact-file-pane {
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  background: #f8fafc;
  display: flex;
  flex-direction: column;
}

.artifact-pane-resizer {
  position: relative;
  background: #eef2f7;
  cursor: col-resize;
}

.artifact-pane-resizer::before {
  content: "";
  position: absolute;
  inset: 0 3px;
  border-radius: 999px;
  background: rgba(100, 116, 139, 0.28);
  opacity: 0;
  transition: opacity 0.16s ease, background 0.16s ease;
}

.artifact-pane-resizer:hover::before,
.artifact-browser.is-resizing .artifact-pane-resizer::before {
  opacity: 1;
  background: rgba(37, 99, 235, 0.45);
}

.artifact-file-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px;
  border-bottom: 1px solid var(--border-subtle);
  background: white;
}

.artifact-file-title {
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 700;
}

.artifact-file-node {
  margin-top: 2px;
  color: var(--text-muted);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 11px;
}

.artifact-tree {
  flex: 1 1 auto;
  min-height: 0;
  overflow: auto;
  padding: 10px;
}

.artifact-tree-group {
  display: grid;
  gap: 6px;
  margin-bottom: 14px;
}

.artifact-tree-group-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 4px;
  color: var(--text-secondary);
  font-size: 11px;
  font-weight: 700;
}

.artifact-file-row {
  display: grid;
  grid-template-columns: auto auto minmax(0, 1fr) auto;
  gap: 8px;
  align-items: center;
  width: 100%;
  min-width: 0;
  padding: 8px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
}

.artifact-file-row:hover {
  background: white;
  border-color: rgba(59, 130, 246, 0.18);
}

.artifact-file-row.active {
  background: white;
  border-color: rgba(59, 130, 246, 0.45);
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
}

.artifact-file-kind {
  padding: 2px 5px;
  border-radius: 4px;
  background: rgba(15, 23, 42, 0.08);
  color: var(--text-secondary);
  font-size: 10px;
  font-weight: 700;
}

.artifact-file-origin {
  padding: 2px 5px;
  border-radius: 4px;
  background: rgba(16, 185, 129, 0.12);
  color: #047857;
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
}

.artifact-file-origin.is-existing {
  background: rgba(100, 116, 139, 0.12);
  color: #64748b;
}

.artifact-file-main {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.artifact-file-name,
.artifact-file-path {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.artifact-file-name {
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 650;
}

.artifact-file-path {
  color: var(--text-muted);
  font-size: 11px;
}

.artifact-file-size {
  color: var(--text-muted);
  font-size: 11px;
  justify-self: end;
}

.artifact-empty,
.artifact-preview-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  padding: 24px;
  color: var(--text-muted);
  font-size: 13px;
  text-align: center;
}

.artifact-preview-placeholder.is-error {
  color: var(--accent-red);
}

.artifact-preview-pane {
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  background: white;
}

.artifact-preview-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 58px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--border-subtle);
  background: white;
}

.artifact-preview-meta {
  min-width: 0;
}

.artifact-preview-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 700;
}

.artifact-preview-sub {
  display: flex;
  gap: 10px;
  margin-top: 3px;
  color: var(--text-muted);
  font-size: 11px;
}

.artifact-preview-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.artifact-download-btn,
.artifact-open-btn {
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  padding: 5px 10px;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 650;
  text-decoration: none;
  background: white;
}

.artifact-download-btn {
  border-color: rgba(59, 130, 246, 0.35);
  color: var(--accent-blue);
}

.artifact-inline-text {
  flex: 1;
  min-height: 0;
  margin: 0;
  padding: 16px;
  overflow: auto;
  background: #0f172a;
  color: #e5e7eb;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.artifact-json-body {
  flex: 1;
  min-height: 0;
  margin: 0;
  padding: 16px;
  overflow: auto;
  background: #f8fafc;
  color: #0f172a;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 12px;
  line-height: 1.6;
}

.artifact-markdown-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 22px 28px 32px;
  color: #1f2937;
  font-size: 14px;
  line-height: 1.7;
}

.artifact-markdown-body :deep(h1),
.artifact-markdown-body :deep(h2),
.artifact-markdown-body :deep(h3) {
  color: #111827;
  font-weight: 750;
  line-height: 1.3;
}

.artifact-markdown-body :deep(h1) {
  margin: 0 0 18px;
  padding-bottom: 10px;
  border-bottom: 1px solid #e5e7eb;
  font-size: 24px;
}

.artifact-markdown-body :deep(h2) {
  margin: 24px 0 10px;
  font-size: 18px;
}

.artifact-markdown-body :deep(h3) {
  margin: 18px 0 8px;
  font-size: 15px;
}

.artifact-markdown-body :deep(p) {
  margin: 8px 0;
}

.artifact-markdown-body :deep(ul),
.artifact-markdown-body :deep(ol) {
  margin: 8px 0 12px;
  padding-left: 22px;
}

.artifact-markdown-body :deep(li) {
  margin: 3px 0;
}

.artifact-markdown-body :deep(a) {
  color: var(--accent-blue);
  text-decoration: none;
}

.artifact-markdown-body :deep(code) {
  border-radius: 4px;
  padding: 1px 4px;
  background: #eef2f7;
  color: #334155;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 12px;
}

.artifact-markdown-body :deep(pre) {
  margin: 12px 0;
  padding: 12px;
  overflow: auto;
  border-radius: 6px;
  background: #f8fafc;
  border: 1px solid #e5e7eb;
}

.artifact-markdown-body :deep(pre code) {
  padding: 0;
  background: transparent;
  color: inherit;
}

.artifact-markdown-body :deep(table) {
  width: 100%;
  margin: 12px 0 16px;
  border-collapse: collapse;
  font-size: 13px;
}

.artifact-markdown-body :deep(th),
.artifact-markdown-body :deep(td) {
  border: 1px solid #e5e7eb;
  padding: 7px 9px;
  vertical-align: top;
  word-break: break-word;
}

.artifact-markdown-body :deep(th) {
  background: #f8fafc;
  color: #374151;
  font-weight: 700;
}

.artifact-markdown-body :deep(blockquote) {
  margin: 12px 0;
  padding: 8px 12px;
  border-left: 3px solid #93c5fd;
  background: #eff6ff;
  color: #334155;
}

.artifact-inline-frame {
  flex: 1;
  min-height: 0;
  width: 100%;
  border: 0;
  background: white;
}

.artifact-image-stage {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 18px;
  background:
    linear-gradient(45deg, #f1f5f9 25%, transparent 25%),
    linear-gradient(-45deg, #f1f5f9 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, #f1f5f9 75%),
    linear-gradient(-45deg, transparent 75%, #f1f5f9 75%);
  background-color: #ffffff;
  background-position: 0 0, 0 10px, 10px -10px, -10px 0;
  background-size: 20px 20px;
}

.artifact-inline-image {
  display: block;
  max-width: 100%;
  height: auto;
  object-fit: contain;
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  background: white;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.12);
}

.artifact-binary-title {
  color: var(--text-primary);
  font-size: 14px;
  font-weight: 700;
}

.artifact-binary-desc {
  margin-top: 6px;
  color: var(--text-muted);
  font-size: 12px;
}

.artifact-preview-dialog :deep(.el-dialog__body) {
  padding: 0;
}

.artifact-preview-state {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 240px;
  color: var(--text-muted);
  font-size: 13px;
}

.artifact-preview-state.is-error {
  color: var(--accent-red);
}

.artifact-preview-text {
  max-height: 70vh;
  min-height: 360px;
  margin: 0;
  padding: 16px;
  overflow: auto;
  background: #0f172a;
  color: #e5e7eb;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.artifact-preview-frame {
  width: 100%;
  height: 72vh;
  border: 0;
  background: white;
}

.artifact-preview-open {
  color: var(--accent-blue);
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
}
</style>
