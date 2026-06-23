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
import { getTask, cancelTask, resumeTaskFromFailed, killTaskProcess, getTaskProcesses, getTaskArtifacts, createArtifactUrl } from '../api'
import { usePipelineStream } from '../composables/usePipelineStream'
import type { TaskExecution, NodeStatus, TaskArtifact } from '../types'
import PipelineFlow from '../components/PipelineFlow.vue'
import StdoutTerminal from '../components/StdoutTerminal.vue'
import NodeLogList from '../components/NodeLogList.vue'
import ProcessMonitorPanel from '../components/ProcessMonitorPanel.vue'
import FeatureChecklistDialog from '../components/FeatureChecklistDialog.vue'
import TestIntentsDialog from '../components/TestIntentsDialog.vue'
import TestExecutionDialog from '../components/TestExecutionDialog.vue'
import TestReportDialog from '../components/TestReportDialog.vue'
import DeviceScreencastPanel from '../components/DeviceScreencastPanel.vue'
import { ElMessage } from 'element-plus'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const taskIdRef = computed(() => route.params.taskId as string)
const task = ref<TaskExecution | null>(null)
const activeNodeId = ref<string | null>(null)
const autoScroll = ref(true)

const { stdoutLines, nodeStatuses, nodeDurations, loopRounds, connected, taskStatus, processes, directExecutionReady, connect, disconnect } = usePipelineStream(taskIdRef as any)

const processExpanded = ref(false)
const activeBottomTab = ref<'log' | 'artifact'>('log')
const expandedArtifactGroups = ref<Set<string>>(new Set())
const hasRunningProcess = computed(() => processes.value.some(p => p.status === 'running'))
const canResumeFromFailed = computed(() => liveStatus.value === 'failed' && task.value?.pipeline.nodes.some(node => node.status === 'failed' || node.sub_nodes.some(subNode => subNode.status === 'failed')))
const artifactsByNode = ref<Record<string, TaskArtifact[]>>({})
const artifactsLoading = ref(false)
const ARTIFACT_PREVIEW_LIMIT = 8
const artifactPreviewLoading = ref(false)
const artifactPreviewError = ref('')
const artifactPreviewKind = ref<'markdown' | 'json' | 'text' | 'frame'>('text')
const artifactPreviewContent = ref('')
const artifactPreviewHtml = ref('')
const artifactPreviewUrl = ref('')
const selectedArtifactPath = ref<string | null>(null)
const artifactSidebarWidth = ref(360)
const artifactBrowserRef = ref<HTMLElement | null>(null)
const isResizingArtifactPane = ref(false)
const ARTIFACT_SIDEBAR_MIN = 260
const ARTIFACT_SIDEBAR_MAX = 620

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

const showChecklistDialog = ref(false)
const showIntentsDialog = ref(false)
const showExecutionDialog = ref(false)
const showReportDialog = ref(false)
const screencastExpanded = ref(true)
const nodeListExpanded = ref(true)

const hasTestDesignNode = computed(() => task.value?.pipeline.nodes.some(node => node.id === 'test-design' || node.id === 'intent-generation') || false)
const hasTestExecutionNode = computed(() => task.value?.pipeline.nodes.some(node => node.id === 'test-execution') || false)
const hasScenarioTestControls = computed(() => task.value?.scenario_id === 'intent-test' || hasTestDesignNode.value || hasTestExecutionNode.value)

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
    // Auto-switch to artifact tab on completion
    activeBottomTab.value = 'artifact'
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

const activeArtifacts = computed(() => {
  if (!activeNodeId.value) return []
  return artifactsByNode.value[activeNodeId.value] || []
})

const selectedArtifact = computed(() => {
  if (!selectedArtifactPath.value) return null
  return activeArtifacts.value.find(artifact => artifact.path === selectedArtifactPath.value) || null
})

const platformOrder: TaskArtifact['platform'][] = ['android', 'harmony', 'ios', 'common']

const platformLabels: Record<TaskArtifact['platform'], string> = {
  android: 'Android',
  harmony: 'HarmonyOS',
  ios: 'iOS',
  common: '分析/报告',
}

function artifactPriority(artifact: TaskArtifact) {
  const name = artifact.name.toLowerCase()
  const path = artifact.path.toLowerCase()
  const label = artifact.label.toLowerCase()
  const text = `${name} ${path} ${label}`

  if (artifact.type === 'apk' || artifact.type === 'aab' || artifact.type === 'hap' || artifact.type === 'har' || artifact.type === 'ipa' || artifact.type === 'framework') return 0
  if (text.includes('final-report') || text.includes('validation-report') || text.includes('migration-report')) return 1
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
        label: platformLabels[platform],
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
  if (artifact.is_text || artifact.type === 'data' || artifact.type === 'report') return true
  return name.endsWith('.pdf') || name.endsWith('.html') || name.endsWith('.htm')
}

function artifactOriginLabel(artifact: TaskArtifact) {
  return artifact.is_current ? '本次' : '历史'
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
    artifactPreviewError.value = e?.message || '预览失败'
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
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
})

async function handleCancel() {
  if (!task.value) return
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
    ElMessage.success('已从失败节点继续执行')
    await refreshTask()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '继续执行失败')
    console.error(e)
  } finally {
    resumingFromFailed.value = false
  }
}

async function handleTestExecutionStarted() {
  showReportDialog.value = false
  activeNodeId.value = 'test-execution'
  activeBottomTab.value = 'log'
  nodeListExpanded.value = true
  await refreshTask()
}

const killingProcess = ref(false)

async function handleKillProcess() {
  if (!task.value || killingProcess.value) return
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
  <div class="flex flex-col h-full" v-if="task">
    <header class="bg-white border-b border-[var(--border-subtle)] px-6 py-3 flex items-center justify-between">
      <div class="flex items-center gap-3">
        <h3 class="text-[15px] font-semibold text-[var(--text-primary)]">{{ task.scenario_name }}</h3>
        <span :style="{ backgroundColor: statusBadgeStyle.bg, color: statusBadgeStyle.text }"
          class="px-2.5 py-0.5 rounded-[6px] text-[11px] font-medium">{{ statusLabel }}</span>
        <span class="text-[11px] text-[var(--text-muted)] font-mono">{{ task.id }}</span>
        <span v-if="connected && liveStatus === 'running'" class="text-[11px] text-[var(--accent-green)] flex items-center gap-1">
          <span class="w-1.5 h-1.5 rounded-full bg-[var(--accent-green)]"></span>{{ t('common.live') }}
        </span>
        <span v-else class="text-[11px] text-[var(--text-muted)]">{{ t('common.offline') }}</span>
      </div>
      <div class="flex items-center gap-2">
        <el-button size="small" @click="refreshTask">{{ t('common.refresh') }}</el-button>
        <template v-if="hasScenarioTestControls">
          <el-button size="small" @click="showChecklistDialog = true">功能清单</el-button>
          <el-button size="small" @click="showIntentsDialog = true">测试用例</el-button>
          <el-button
            v-if="hasTestExecutionNode"
            size="small"
            type="primary"
            @click="showExecutionDialog = true"
          >
            {{ t('testExecution.title') }}
          </el-button>
          <el-button size="small" @click="showReportDialog = true">{{ t('testReport.title') }}</el-button>
        </template>
        <el-button
          v-if="canResumeFromFailed"
          size="small"
          type="primary"
          :loading="resumingFromFailed"
          @click="handleResumeFromFailed"
        >
          从失败节点继续
        </el-button>
        <el-button v-if="liveStatus === 'running' || liveStatus === 'created'" size="small" type="danger" @click="handleCancel">{{ t('common.cancel') }}</el-button>
      </div>
    </header>

    <section class="bg-white border-b border-[var(--border-subtle)] px-6 py-4">
      <PipelineFlow
        :nodes="task.pipeline.nodes"
        :node-statuses="nodeStatuses"
        :node-durations="nodeDurations"
        :loop-rounds="loopRounds"
        :active-node-id="activeNodeId"
        @node-click="selectNode"
      />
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
    <section class="flex-1 flex overflow-hidden">
      <div class="flex-1 flex flex-col min-w-0">
        <!-- Tab bar -->
        <div class="flex items-center justify-between bg-[#1e1e2e] border-b border-white/5">
          <div class="flex">
            <button
              class="px-4 py-2 text-[12px] font-medium transition-colors border-b-2"
              :class="activeBottomTab === 'log'
                ? 'text-[#00d2ff] border-[#00d2ff]'
                : 'text-white/40 border-transparent hover:text-white/70'"
              @click="activeBottomTab = 'log'"
            >
              日志输出
            </button>
            <button
              class="px-4 py-2 text-[12px] font-medium transition-colors border-b-2"
              :class="activeBottomTab === 'artifact'
                ? 'text-[#00d2ff] border-[#00d2ff]'
                : 'text-white/40 border-transparent hover:text-white/70'"
              @click="openArtifactTab"
            >
              生成产物
            </button>
          </div>
          <!-- Log controls (only visible on log tab) -->
          <div v-if="activeBottomTab === 'log'" class="flex items-center gap-3 pr-4">
            <span v-if="activeNodeId" class="font-mono text-[#00d2ff] text-[12px]">{{ activeNodeId }}</span>
            <span v-else class="text-white/30 text-[12px]">{{ t('pipeline.selectNode') }}</span>
            <label class="flex items-center gap-1.5 cursor-pointer text-white/60 hover:text-white/80 transition-colors">
              <input type="checkbox" v-model="autoScroll" class="accent-[#4f6ef]" /> {{ t('pipeline.autoScroll') }}
            </label>
          </div>
        </div>

        <!-- Tab content: Log -->
        <div v-show="activeBottomTab === 'log'" class="flex-1 flex overflow-hidden">
          <StdoutTerminal
            :lines="getStdoutForNode(activeNodeId || '')"
            :auto-scroll="autoScroll"
            :node-id="activeNodeId || ''"
            :task-id="task.id"
            :is-live="activeLogIsLive"
            class="flex-1"
          />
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
                  <div class="artifact-file-title">KMP 节点产物</div>
                  <div v-if="activeNodeId" class="artifact-file-node">{{ activeNodeId }}</div>
                </div>
                <el-button size="small" text :loading="artifactsLoading" @click="refreshArtifacts">刷新</el-button>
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
                    <span class="artifact-file-size">{{ artifact.is_directory ? '目录' : formatSize(artifact.size) }}</span>
                  </button>
                  <button
                    v-if="group.hiddenCount"
                    type="button"
                    class="artifact-more"
                    @click="toggleArtifactGroup(group.key)"
                  >
                    {{ group.expanded ? '收起' : `显示其余 ${group.hiddenCount} 个文件` }}
                  </button>
                </div>
              </div>
              <div v-else class="artifact-empty">
                当前节点暂无 KMP 分析、迁移、验证或构建产物。
              </div>
            </aside>
            <div
              class="artifact-pane-resizer"
              role="separator"
              aria-orientation="vertical"
              title="拖拽调整文件列表宽度"
              @mousedown="startArtifactPaneResize"
            ></div>
            <section class="artifact-preview-pane">
              <div v-if="selectedArtifact" class="artifact-preview-toolbar">
                <div class="artifact-preview-meta">
                  <div class="artifact-preview-name" :title="selectedArtifact.path">{{ selectedArtifact.name }}</div>
                  <div class="artifact-preview-sub">
                    <span>{{ artifactTypeLabel(selectedArtifact) }}</span>
                    <span>{{ selectedArtifact.is_directory ? '目录' : formatSize(selectedArtifact.size) }}</span>
                    <span>{{ artifactOriginLabel(selectedArtifact) }}</span>
                  </div>
                </div>
                <div class="artifact-preview-actions">
                  <a
                    v-if="!selectedArtifact.is_directory"
                    class="artifact-download-btn"
                    :href="artifactUrl(selectedArtifact.path)"
                    :download="selectedArtifact.name"
                  >
                    下载
                  </a>
                  <a
                    class="artifact-open-btn"
                    :href="artifactUrl(selectedArtifact.path)"
                    target="_blank"
                  >
                    新窗口
                  </a>
                </div>
              </div>
              <div v-if="!selectedArtifact" class="artifact-preview-placeholder">
                选择左侧文件查看内容。
              </div>
              <div v-else-if="artifactPreviewLoading" class="artifact-preview-placeholder">加载中...</div>
              <div v-else-if="artifactPreviewError" class="artifact-preview-placeholder is-error">{{ artifactPreviewError }}</div>
              <iframe
                v-else-if="isArtifactPreviewable(selectedArtifact) && artifactPreviewKind === 'frame'"
                class="artifact-inline-frame"
                :src="artifactPreviewUrl"
              ></iframe>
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
                <div class="artifact-binary-title">该文件类型不支持内嵌预览</div>
                <div class="artifact-binary-desc">请使用右上角“下载”保存文件，或“新窗口”交给浏览器处理。</div>
              </div>
            </section>
          </div>
        </div>
      </div>
      <div
        v-if="hasScenarioTestControls"
        class="sidebar-container border-l border-[var(--border-subtle)] bg-white flex flex-col flex-shrink-0 overflow-hidden"
        style="width: 340px"
      >
        <DeviceScreencastPanel v-model:expanded="screencastExpanded" />
        <div
          class="nodelist-wrapper flex flex-col min-h-0"
          :class="screencastExpanded
            ? (nodeListExpanded ? 'h-[140px] flex-shrink-0' : 'flex-shrink-0')
            : 'flex-1'"
        >
          <div class="nodelist-header" @click="nodeListExpanded = !nodeListExpanded">
            <span class="nodelist-title">
              <span class="nodelist-icon">📋</span>
              {{ t('pipeline.nodeList') }}
            </span>
            <span class="expand-icon">{{ nodeListExpanded ? '▾' : '▸' }}</span>
          </div>
          <NodeLogList
            v-show="nodeListExpanded"
            :nodes="task.pipeline.nodes"
            :node-statuses="nodeStatuses"
            :node-durations="nodeDurations"
            :loop-rounds="loopRounds"
            :active-node-id="activeNodeId"
            @select="selectNode"
            class="flex-1 min-h-0"
          />
        </div>
      </div>
    </section>
  </div>
  <div v-else class="flex items-center justify-center h-full text-[var(--text-muted)]">Loading...</div>

  <FeatureChecklistDialog
    v-model="showChecklistDialog"
    :task-id="task?.id || ''"
  />
  <TestIntentsDialog
    v-model="showIntentsDialog"
    :task-id="task?.id || ''"
  />
  <TestExecutionDialog
    v-model="showExecutionDialog"
    :task-id="task?.id || ''"
    @started="handleTestExecutionStarted"
  />
  <TestReportDialog
    v-model="showReportDialog"
    :task-id="task?.id || ''"
  />
</template>

<style scoped>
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

.nodelist-wrapper {
  border-top: 1px solid var(--border-subtle);
}

.nodelist-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  cursor: pointer;
  user-select: none;
  background: var(--bg-page);
  border-bottom: 1px solid var(--border-subtle);
}

.nodelist-header:hover {
  background: rgba(79, 110, 255, 0.04);
}

.nodelist-title {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
}

.nodelist-icon {
  font-size: 14px;
}

.expand-icon {
  color: var(--text-muted);
  font-size: 11px;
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
}

.artifact-browser.is-resizing {
  cursor: col-resize;
  user-select: none;
}

.artifact-file-pane {
  min-width: 0;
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
