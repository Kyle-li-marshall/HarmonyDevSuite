<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { getTask, cancelTask, killTaskProcess, getTaskProcesses } from '../api'
import { usePipelineStream } from '../composables/usePipelineStream'
import type { TaskExecution, NodeStatus } from '../types'
import PipelineFlow from '../components/PipelineFlow.vue'
import StdoutTerminal from '../components/StdoutTerminal.vue'
import NodeLogList from '../components/NodeLogList.vue'
import ProcessMonitorPanel from '../components/ProcessMonitorPanel.vue'
import FeatureChecklistDialog from '../components/FeatureChecklistDialog.vue'
import TestIntentsDialog from '../components/TestIntentsDialog.vue'
import TestExecutionDialog from '../components/TestExecutionDialog.vue'
import TestReportDialog from '../components/TestReportDialog.vue'
import DeviceScreencastPanel from '../components/DeviceScreencastPanel.vue'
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
const hasRunningProcess = computed(() => processes.value.some(p => p.status === 'running'))

const showChecklistDialog = ref(false)
const showIntentsDialog = ref(false)
const showExecutionDialog = ref(false)
const showReportDialog = ref(false)
const screencastExpanded = ref(true)
const nodeListExpanded = ref(true)

watch(directExecutionReady, (ready) => {
  if (ready) {
    showExecutionDialog.value = true
    ElMessage.success(t('testExecution.pipelineReady'))
  }
})

const liveStatus = computed(() => {
  if (taskStatus.value) return taskStatus.value as NodeStatus
  return task.value?.status || 'created'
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
  }
})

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

function refreshTask() {
  if (!task.value) return
  getTask(task.value.id).then(res => { task.value = res.data })
}

onMounted(async () => {
  const id = route.params.taskId as string
  try {
    const res = await getTask(id)
    task.value = res.data

    // Restore historical stdout lines from REST data (for completed/past tasks)
    for (const node of task.value.pipeline.nodes) {
      if (node.stdout_lines && node.stdout_lines.length > 0) {
        stdoutLines.value[node.id] = [...node.stdout_lines]
      }
      // Also restore from sub-nodes (loop nodes)
      if (node.sub_nodes) {
        for (const sn of node.sub_nodes) {
          if (sn.stdout_lines && sn.stdout_lines.length > 0) {
            stdoutLines.value[sn.id] = [...sn.stdout_lines]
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
        <span v-if="connected" class="text-[11px] text-[var(--accent-green)] flex items-center gap-1">
          <span class="w-1.5 h-1.5 rounded-full bg-[var(--accent-green)]"></span>{{ t('common.live') }}
        </span>
        <span v-else class="text-[11px] text-[var(--text-muted)]">{{ t('common.offline') }}</span>
      </div>
      <div class="flex items-center gap-2">
        <el-button size="small" @click="refreshTask">{{ t('common.refresh') }}</el-button>
        <el-button v-if="liveStatus === 'running'" size="small" type="danger" @click="handleCancel">{{ t('common.cancel') }}</el-button>
        <template v-if="task.scenario_id === 'intent-test'">
          <el-button size="small" @click="showChecklistDialog = true">功能清单</el-button>
          <el-button size="small" @click="showIntentsDialog = true">测试用例</el-button>
          <el-button size="small" type="primary" @click="showExecutionDialog = true">{{ t('testExecution.title') }}</el-button>
          <el-button size="small" @click="showReportDialog = true">{{ t('testReport.title') }}</el-button>
        </template>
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

    <section class="flex-1 flex overflow-hidden">
      <div class="flex-1 flex flex-col min-w-0">
        <div class="px-4 py-2 bg-[#1e1e2e] text-white/80 text-[12px] flex items-center justify-between border-b border-white/5">
          <span>
            <span class="text-white/40 mr-2">{{ t('pipeline.output') }}</span>
            <span v-if="activeNodeId" class="font-mono text-[#00d2ff]">{{ activeNodeId }}</span>
            <span v-else class="text-white/30">{{ t('pipeline.selectNode') }}</span>
          </span>
          <label class="flex items-center gap-1.5 cursor-pointer text-white/60 hover:text-white/80 transition-colors">
            <input type="checkbox" v-model="autoScroll" class="accent-[#4f6ef]" /> {{ t('pipeline.autoScroll') }}
          </label>
        </div>
        <StdoutTerminal
          :lines="getStdoutForNode(activeNodeId || '')"
          :auto-scroll="autoScroll"
          :node-id="activeNodeId || ''"
          class="flex-1"
        />
      </div>
      <div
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

.sidebar-container {
  min-width: 0;
}

.nodelist-wrapper {
  overflow: hidden;
}

.nodelist-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  cursor: pointer;
  user-select: none;
  transition: background 0.15s;
  background: var(--bg-page, #f9fafb);
  border-bottom: 1px solid var(--border-subtle, #e5e7eb);
  flex-shrink: 0;
}

.nodelist-header:hover {
  background: rgba(79, 110, 255, 0.04);
}

.nodelist-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary, #111827);
}

.nodelist-icon {
  font-size: 14px;
}

.expand-icon {
  font-size: 11px;
  color: var(--text-muted, #9ca3af);
}
</style>