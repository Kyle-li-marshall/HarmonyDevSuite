<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { getTask, cancelTask, killTaskProcess, getTaskProcesses, getTaskArtifacts, createArtifactUrl } from '../api'
import { usePipelineStream } from '../composables/usePipelineStream'
import type { TaskExecution, NodeStatus, TaskArtifact } from '../types'
import PipelineFlow from '../components/PipelineFlow.vue'
import StdoutTerminal from '../components/StdoutTerminal.vue'
import NodeLogList from '../components/NodeLogList.vue'
import ProcessMonitorPanel from '../components/ProcessMonitorPanel.vue'
import ArtifactPanel from '../components/ArtifactPanel.vue'
import FeatureChecklistDialog from '../components/FeatureChecklistDialog.vue'
import TestIntentsDialog from '../components/TestIntentsDialog.vue'
import TestExecutionDialog from '../components/TestExecutionDialog.vue'
import TestReportDialog from '../components/TestReportDialog.vue'
import { ElButton, ElTag, ElMessage } from 'element-plus'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const taskIdRef = computed(() => route.params.taskId as string)
const task = ref<TaskExecution | null>(null)
const activeNodeId = ref<string | null>(null)
const autoScroll = ref(true)

const { stdoutLines, nodeStatuses, nodeDurations, loopRounds, connected, taskStatus, processes, directExecutionReady, connect, disconnect } = usePipelineStream(taskIdRef as any)

const processExpanded = ref(false)
const artifactExpanded = ref(false)
const artifactRef = ref<InstanceType<typeof ArtifactPanel> | null>(null)
const activeBottomTab = ref<'log' | 'artifact'>('log')
const expandedArtifactGroups = ref<Set<string>>(new Set())
const hasRunningProcess = computed(() => processes.value.some(p => p.status === 'running'))
const artifactsByNode = ref<Record<string, TaskArtifact[]>>({})
const artifactsLoading = ref(false)
const ARTIFACT_PREVIEW_LIMIT = 8

const showChecklistDialog = ref(false)
const showIntentsDialog = ref(false)
const showExecutionDialog = ref(false)
const showReportDialog = ref(false)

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

watch(currentRunningNodeId, (id) => {
  if (id) activeNodeId.value = id
})

watch(liveStatus, (newStatus) => {
  if (newStatus === 'completed' || newStatus === 'failed' || newStatus === 'cancelled') {
    refreshTask()
    // Auto-switch to artifact tab on completion
    activeBottomTab.value = 'artifact'
    refreshArtifacts()
    setTimeout(() => artifactRef.value?.loadArtifacts(), 500)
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

function artifactActionLabel(artifact: TaskArtifact) {
  if (artifact.is_directory) return '路径'
  return artifact.is_text || artifact.type === 'report' ? '打开' : '下载'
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
              @click="activeBottomTab = 'artifact'; artifactRef?.loadArtifacts()"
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
            :is-live="liveStatus === 'running'"
            class="flex-1"
          />
          <NodeLogList
            :nodes="task.pipeline.nodes"
            :node-statuses="nodeStatuses"
            :node-durations="nodeDurations"
            :loop-rounds="loopRounds"
            :active-node-id="activeNodeId"
            @select="selectNode"
            class="w-[280px] border-l border-[var(--border-subtle)] bg-white"
          />
        </div>

        <!-- Tab content: Artifacts -->
        <div v-show="activeBottomTab === 'artifact'" class="flex-1 overflow-hidden bg-white flex flex-col">
          <div class="border-b border-[var(--border-subtle)] px-4 py-3 shrink-0">
            <div class="flex items-center justify-between mb-2">
              <div class="flex items-center gap-2">
                <span class="text-[12px] font-semibold text-[var(--text-primary)]">KMP 节点产物</span>
                <span v-if="activeNodeId" class="text-[11px] text-[var(--text-muted)] font-mono">{{ activeNodeId }}</span>
                <el-tag v-if="activeArtifacts.length" size="small" type="info">{{ activeArtifacts.length }}</el-tag>
              </div>
              <el-button size="small" text :loading="artifactsLoading" @click="refreshArtifacts">刷新</el-button>
            </div>
            <div v-if="groupedArtifacts.length" class="artifact-platforms">
              <div v-for="group in groupedArtifacts" :key="group.platform" class="artifact-platform">
                <div class="artifact-platform-header">
                  <span>{{ group.label }}</span>
                  <span>{{ group.visibleArtifacts.length }} / {{ group.artifacts.length }}</span>
                </div>
                <div class="artifact-list">
                  <component
                    :is="artifact.is_directory ? 'div' : 'a'"
                    v-for="artifact in group.visibleArtifacts"
                    :key="artifact.path"
                    :href="artifact.is_directory ? undefined : artifactUrl(artifact.path)"
                    target="_blank"
                    class="artifact-item"
                    :download="artifact.is_directory || artifact.is_text || artifact.type === 'report' ? undefined : artifact.name"
                  >
                    <span class="artifact-kind">{{ artifactTypeLabel(artifact) }}</span>
                    <span class="artifact-name" :title="artifact.path">{{ artifact.name }}</span>
                    <span class="artifact-path">{{ artifact.label }} · {{ artifact.path }}</span>
                    <span class="artifact-origin" :class="{ 'is-existing': !artifact.is_current }">{{ artifactOriginLabel(artifact) }}</span>
                    <span class="artifact-size">{{ artifact.is_directory ? '目录' : formatSize(artifact.size) }}</span>
                    <span class="artifact-action">{{ artifactActionLabel(artifact) }}</span>
                  </component>
                </div>
                <button
                  v-if="group.hiddenCount"
                  type="button"
                  class="artifact-more"
                  @click="toggleArtifactGroup(group.key)"
                >
                  {{ group.expanded ? '收起' : `显示其余 ${group.hiddenCount} 个产物` }}
                </button>
              </div>
            </div>
            <div v-else class="text-[12px] text-[var(--text-muted)]">
              当前节点暂无 KMP 分析、迁移、验证或构建产物。
            </div>
          </div>
          <ArtifactPanel
            ref="artifactRef"
            :task-id="task.id"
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
    @started="showReportDialog = true"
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
</style>
