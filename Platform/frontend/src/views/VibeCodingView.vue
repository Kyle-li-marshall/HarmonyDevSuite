<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus/es/components/message/index'
import {
  ArrowRight,
  ChatDotRound,
  CircleCheck,
  CircleClose,
  Clock,
  FolderOpened,
  Loading,
  Refresh,
  VideoPlay,
} from '@element-plus/icons-vue'

type VibeAgentType = 'deveco-coder' | 'opencode'

interface VibeAgentOption {
  id: VibeAgentType
  label: string
  available: boolean
}

interface VibeSession {
  id: string
  title: string
  slug: string
  directory: string
  agent: string
  model: string
  created_at: number | null
  updated_at: number | null
  web_path: string
}

interface VibeHistoryTask {
  id: string
  scenario_id: string | null
  scenario_name: string | null
  status: string
  created_at: string
  target_path: string
  sessions: VibeSession[]
}

const VIBE_PORT = 21300
const vibeStarting = ref(false)
const vibeStartingMessage = ref('')
const vibeReady = ref(false)
const vibeError = ref('')
const vibePort = ref(VIBE_PORT)
const vibePid = ref<number | null>(null)
const targetPath = ref('')
const selectedAgentType = ref<VibeAgentType>('deveco-coder')
const availableAgents = ref<VibeAgentOption[]>([
  { id: 'deveco-coder', label: 'DevEco Code', available: true },
  { id: 'opencode', label: 'OpenCode', available: true },
])
const historyLoading = ref(false)
const historyOpen = ref(false)
const historyTasks = ref<VibeHistoryTask[]>([])
const selectedTaskId = ref('')
const selectedSessionId = ref('')
const activeSession = ref<VibeSession | null>(null)

const selectedTask = computed(() =>
  historyTasks.value.find(task => task.id === selectedTaskId.value) || null
)
const selectedSessions = computed(() => selectedTask.value?.sessions || [])
const selectedSession = computed(() =>
  selectedSessions.value.find(session => session.id === selectedSessionId.value) || null
)
const vibeWebUrl = computed(() => {
  const base = `http://127.0.0.1:${vibePort.value}`
  return activeSession.value ? `${base}${activeSession.value.web_path}` : base
})

function applyAgentState(data: any) {
  if (Array.isArray(data.available_agents)) {
    availableAgents.value = data.available_agents
  }
  if (data.agent_type === 'deveco-coder' || data.agent_type === 'opencode') {
    selectedAgentType.value = data.agent_type
  }
}

function shortDirectory(directory: string): string {
  const parts = directory.split(/[\\/]/).filter(Boolean)
  if (parts.length <= 3) return directory
  return `…/${parts.slice(-3).join('/')}`
}

function formatHistoryTime(value: number | string | null): string {
  if (!value) return ''
  const date = typeof value === 'number' ? new Date(value) : new Date(value)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString()
}

function statusLabel(status: string): string {
  const labels: Record<string, string> = {
    created: '待执行',
    running: '运行中',
    paused: '已暂停',
    completed: '已完成',
    failed: '失败',
    cancelled: '已取消',
  }
  return labels[status] || status
}

async function loadHistory() {
  if (!vibeReady.value || historyLoading.value) return
  historyLoading.value = true
  try {
    const res = await axios.get('/api/vibe-coding/history')
    historyTasks.value = res.data.tasks || []
    const currentTask = historyTasks.value.find(task => task.id === selectedTaskId.value)
    if (!currentTask) {
      selectedTaskId.value = historyTasks.value[0]?.id || ''
    }
    const currentSessions = (
      historyTasks.value.find(task => task.id === selectedTaskId.value)?.sessions || []
    )
    if (!currentSessions.some(session => session.id === selectedSessionId.value)) {
      selectedSessionId.value = currentSessions[0]?.id || ''
    }
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '加载历史会话失败')
  } finally {
    historyLoading.value = false
  }
}

function selectHistoryTask() {
  selectedSessionId.value = selectedSessions.value[0]?.id || ''
}

function restoreSession() {
  const session = selectedSession.value
  if (!session) {
    ElMessage.warning('请选择要恢复的 Session')
    return
  }
  targetPath.value = session.directory
  activeSession.value = session
  historyOpen.value = false
  ElMessage.success(`已恢复：${session.title}`)
}

async function toggleHistory() {
  historyOpen.value = !historyOpen.value
  if (historyOpen.value) await loadHistory()
}

async function selectFolder() {
  // Prompt user for path via window.prompt as fallback
  const path = window.prompt('输入项目路径 (Project path):', targetPath.value)
  if (path) {
    targetPath.value = path.trim()
    vibeError.value = ''
  }
}

async function startVibe(restart = false) {
  if (vibeStarting.value || (vibeReady.value && !restart)) return
  if (!targetPath.value) {
    ElMessage.warning('请先输入项目路径')
    return
  }
  vibeStarting.value = true
  const selectedAgent = availableAgents.value.find(agent => agent.id === selectedAgentType.value)
  vibeStartingMessage.value = restart
    ? `正在切换到 ${selectedAgent?.label || selectedAgentType.value}…`
    : `正在启动 ${selectedAgent?.label || selectedAgentType.value}…`
  if (restart) vibeReady.value = false
  vibeError.value = ''
  try {
    const res = await axios.post('/api/vibe-coding/start', {
      port: VIBE_PORT,
      target_path: targetPath.value,
      agent_type: selectedAgentType.value,
    })
    if (res.data.status === 'ok') {
      applyAgentState(res.data)
      vibePort.value = res.data.port || VIBE_PORT
      vibePid.value = res.data.pid || null
      vibeReady.value = true
      await loadHistory()
    } else {
      vibeError.value = res.data.detail || '启动失败'
    }
  } catch (e: any) {
    vibeError.value = e?.response?.data?.detail || e?.message || '启动失败'
  } finally {
    vibeStarting.value = false
    vibeStartingMessage.value = ''
  }
}

async function switchAgent(agent: VibeAgentOption) {
  if (!agent.available || vibeStarting.value) return
  if (selectedAgentType.value === agent.id && vibeReady.value) return

  selectedAgentType.value = agent.id
  activeSession.value = null
  historyOpen.value = false
  historyTasks.value = []
  selectedTaskId.value = ''
  selectedSessionId.value = ''
  await startVibe(true)
  if (vibeReady.value) ElMessage.success(`已切换到 ${agent.label}`)
}

async function stopVibe() {
  try {
    await axios.post('/api/vibe-coding/stop', {})
  } catch {}
  vibeReady.value = false
  vibePid.value = null
  activeSession.value = null
  historyOpen.value = false
}

onMounted(async () => {
  // Check if already running
  try {
    const res = await axios.get('/api/vibe-coding/status')
    applyAgentState(res.data)
    targetPath.value = res.data.default_target_path || ''
    if (res.data.status === 'running') {
      vibePort.value = res.data.port || VIBE_PORT
      vibePid.value = res.data.pid || null
      vibeReady.value = true
      await loadHistory()
      return
    }
  } catch {}
  // Auto-start deveco serve with default path
  await startVibe()
})

onUnmounted(() => {
  // Don't stop on unmount — keep running in background
})
</script>

<template>
  <div class="h-full flex flex-col bg-[#1a1a2e]">
    <!-- Toolbar -->
    <div class="flex items-center gap-3 px-4 py-2.5 border-b border-white/10 bg-[#0f0f1e] flex-shrink-0">
      <!-- Server info -->
      <div class="flex items-center gap-2.5 flex-shrink-0">
        <span class="vibe-brand">VibeCoding</span>
        <div class="agent-switcher" data-testid="vibe-agent-switcher">
          <button
            v-for="agent in availableAgents"
            :key="agent.id"
            :class="[
              'agent-option',
              {
                active: selectedAgentType === agent.id,
                switching: vibeStarting && selectedAgentType === agent.id,
              },
            ]"
            :disabled="!agent.available || vibeStarting"
            :title="agent.available ? `切换到 ${agent.label}` : `${agent.label} 未安装`"
            :data-testid="`vibe-agent-${agent.id}`"
            @click="switchAgent(agent)"
          >
            <span class="agent-status-dot" />
            {{ agent.label }}
          </button>
        </div>
        <span v-if="vibeReady" class="server-meta">
          <span class="server-live-dot" />
          :{{ vibePort }}
          <span v-if="vibePid" class="server-pid">PID {{ vibePid }}</span>
        </span>
      </div>
      <button
        v-if="!vibeReady"
        class="min-w-0 max-w-[420px] flex items-center gap-1.5 px-2.5 py-1.5 rounded bg-white/5 text-white/60 hover:bg-white/10 transition-colors"
        :title="targetPath || '选择项目目录'"
        @click="selectFolder"
      >
        <el-icon :size="13" class="flex-shrink-0"><FolderOpened /></el-icon>
        <span class="text-xs truncate">{{ targetPath || '选择项目目录' }}</span>
      </button>
      <div v-if="vibeReady" class="relative">
        <button
          :class="['history-trigger', { active: historyOpen }]"
          data-testid="vibe-history-toggle"
          @click="toggleHistory"
        >
          <el-icon :size="13"><Clock /></el-icon>
          历史记录
          <span v-if="historyTasks.length" class="history-count">{{ historyTasks.length }}</span>
        </button>
        <div
          v-if="historyOpen"
          class="history-panel"
          data-testid="vibe-history-panel"
        >
          <div class="history-panel-header">
            <div>
              <p class="history-title">继续之前的工作</p>
              <p class="history-subtitle">从历史任务中恢复 Agent Session</p>
            </div>
            <button
              class="history-refresh"
              :disabled="historyLoading"
              title="刷新历史会话"
              @click="loadHistory"
            >
              <el-icon :class="{ 'animate-spin': historyLoading }"><Refresh /></el-icon>
            </button>
          </div>
          <div v-if="historyLoading && !historyTasks.length" class="history-empty">
            <el-icon class="animate-spin" :size="18"><Loading /></el-icon>
            正在加载历史会话...
          </div>
          <div v-else-if="!historyTasks.length" class="history-empty">
            <el-icon :size="20"><ChatDotRound /></el-icon>
            暂无可恢复的历史 Session
          </div>
          <template v-else>
            <label class="task-filter">
              <span>任务</span>
              <select
                v-model="selectedTaskId"
                data-testid="vibe-history-task-select"
                @change="selectHistoryTask"
              >
                <option v-for="task in historyTasks" :key="task.id" :value="task.id">
                  {{ task.scenario_name || task.scenario_id || task.id }} · {{ statusLabel(task.status) }}
                </option>
              </select>
              <span v-if="selectedTask" class="task-time">{{ formatHistoryTime(selectedTask.created_at) }}</span>
            </label>

            <div class="session-list" data-testid="vibe-history-session-list">
              <button
                v-for="session in selectedSessions"
                :key="session.id"
                :class="['session-card', { selected: selectedSessionId === session.id }]"
                :data-session-id="session.id"
                @click="selectedSessionId = session.id"
              >
                <span class="session-icon">
                  <el-icon v-if="selectedSessionId === session.id"><CircleCheck /></el-icon>
                  <el-icon v-else><ChatDotRound /></el-icon>
                </span>
                <span class="session-card-body">
                  <span class="session-card-title">{{ session.title }}</span>
                  <span class="session-card-meta">
                    {{ formatHistoryTime(session.updated_at) }}
                    <span>·</span>
                    {{ session.agent || 'Agent' }}
                    <span v-if="session.model">· {{ session.model }}</span>
                  </span>
                  <span class="session-card-path" :title="session.directory">
                    {{ shortDirectory(session.directory) }}
                  </span>
                </span>
                <el-icon class="session-arrow"><ArrowRight /></el-icon>
              </button>
            </div>
            <div class="history-panel-footer">
              <span>{{ selectedSessions.length }} 个 Session</span>
              <button
                class="restore-button"
                data-testid="vibe-history-restore"
                :disabled="!selectedSession"
                @click="restoreSession"
              >
                继续会话
                <el-icon><ArrowRight /></el-icon>
              </button>
            </div>
          </template>
        </div>
      </div>
      <span
        v-if="activeSession"
        class="active-session-chip"
        :title="activeSession.title"
      >
        <span class="active-session-dot" />
        {{ activeSession.title }}
      </span>
      <div class="flex-1" />
      <!-- Status -->
      <span v-if="vibeStarting" class="text-amber-400 text-xs flex items-center gap-1">
        <el-icon class="animate-spin"><Loading /></el-icon>
        {{ vibeStartingMessage }}
      </span>
      <span v-else-if="vibeReady" class="text-green-400 text-xs">已连接</span>
      <span v-else-if="vibeError" class="text-red-400 text-xs truncate max-w-[200px]" :title="vibeError">{{ vibeError }}</span>
      <!-- Start/Stop button -->
      <button
        v-if="!vibeReady && !vibeStarting"
        class="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium bg-[#00d2ff]/20 text-[#00d2ff] hover:bg-[#00d2ff]/30 transition-colors"
        @click="startVibe()"
      >
        <el-icon :size="13"><VideoPlay /></el-icon>
        启动
      </button>
      <button
        v-if="vibeReady"
        class="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium bg-red-500/20 text-red-400 hover:bg-red-500/30 transition-colors"
        @click="stopVibe"
      >
        <el-icon :size="13"><CircleClose /></el-icon>
        停止
      </button>
    </div>

    <!-- Content area -->
    <div class="flex-1 relative overflow-hidden">
      <!-- Error state -->
      <div v-if="vibeError && !vibeReady" class="absolute inset-0 flex flex-col items-center justify-center text-white/40 px-8">
        <el-icon :size="48" class="text-red-400/60 mb-3"><CircleClose /></el-icon>
        <p class="text-sm mb-2 text-red-400/80">VibeCoding 暂不可用</p>
        <p class="text-xs text-white/30 mb-4 text-center max-w-md">{{ vibeError }}</p>
        <button
          class="px-4 py-2 rounded text-xs bg-[#00d2ff]/20 text-[#00d2ff] hover:bg-[#00d2ff]/30 transition-colors"
          @click="startVibe()"
        >
          重试
        </button>
      </div>
      <!-- Idle state -->
      <div v-else-if="!vibeReady && !vibeStarting" class="absolute inset-0 flex flex-col items-center justify-center text-white/30">
        <el-icon :size="48" class="text-white/20 mb-3"><VideoPlay /></el-icon>
        <p class="text-sm mb-1 text-white/50">VibeCoding</p>
        <p class="text-xs text-white/20">输入项目路径后点击"启动"开始交互式编码</p>
      </div>
      <!-- iframe -->
      <iframe
        v-if="vibeReady"
        :src="vibeWebUrl"
        class="w-full h-full border-0"
        allow="clipboard-read; clipboard-write; fullscreen"
      ></iframe>
    </div>
  </div>
</template>

<style scoped>
.vibe-brand {
  color: #62e4ff;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.01em;
}

.agent-switcher {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 2px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.035);
}

.agent-option {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 9px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: rgba(255, 255, 255, 0.42);
  font-size: 11px;
  font-weight: 550;
  cursor: pointer;
  transition: color 0.15s ease, background 0.15s ease, box-shadow 0.15s ease;
}

.agent-option:hover:not(:disabled) {
  color: rgba(255, 255, 255, 0.78);
  background: rgba(255, 255, 255, 0.055);
}

.agent-option.active {
  color: #dffaff;
  background: rgba(0, 210, 255, 0.14);
  box-shadow: inset 0 0 0 1px rgba(0, 210, 255, 0.2);
}

.agent-option:disabled {
  cursor: not-allowed;
  opacity: 0.28;
}

.agent-status-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.24);
}

.agent-option.active .agent-status-dot {
  background: #31d98b;
  box-shadow: 0 0 7px rgba(49, 217, 139, 0.7);
}

.agent-option.switching .agent-status-dot {
  animation: vibe-agent-pulse 0.9s ease-in-out infinite;
}

@keyframes vibe-agent-pulse {
  50% {
    opacity: 0.35;
    transform: scale(0.72);
  }
}

.server-meta {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: rgba(116, 239, 173, 0.7);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 10px;
}

.server-live-dot,
.active-session-dot {
  width: 5px;
  height: 5px;
  flex-shrink: 0;
  border-radius: 50%;
  background: #31d98b;
}

.server-pid {
  color: rgba(255, 255, 255, 0.23);
}

.history-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 9px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.045);
  color: rgba(255, 255, 255, 0.55);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.history-trigger:hover,
.history-trigger.active {
  border-color: rgba(0, 210, 255, 0.16);
  background: rgba(0, 210, 255, 0.11);
  color: #62e4ff;
}

.history-count {
  min-width: 18px;
  padding: 1px 5px;
  border-radius: 9px;
  background: rgba(0, 210, 255, 0.12);
  color: rgba(98, 228, 255, 0.75);
  font-size: 9px;
  line-height: 15px;
  text-align: center;
}

.history-panel {
  position: absolute;
  z-index: 30;
  top: calc(100% + 9px);
  left: 0;
  width: 420px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 12px;
  background: rgba(20, 20, 36, 0.98);
  box-shadow: 0 22px 55px rgba(4, 6, 18, 0.42), 0 3px 12px rgba(4, 6, 18, 0.28);
  backdrop-filter: blur(18px);
}

.history-panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 15px 16px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.065);
}

.history-title {
  color: rgba(255, 255, 255, 0.9);
  font-size: 13px;
  font-weight: 650;
}

.history-subtitle {
  margin-top: 3px;
  color: rgba(255, 255, 255, 0.34);
  font-size: 10px;
}

.history-refresh {
  display: grid;
  width: 28px;
  height: 28px;
  place-items: center;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.035);
  color: rgba(255, 255, 255, 0.45);
  cursor: pointer;
}

.history-refresh:hover:not(:disabled) {
  border-color: rgba(0, 210, 255, 0.2);
  color: #62e4ff;
}

.history-refresh:disabled { opacity: 0.4; }

.history-empty {
  display: flex;
  min-height: 150px;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: rgba(255, 255, 255, 0.32);
  font-size: 11px;
}

.task-filter {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 12px 14px 8px;
  padding: 8px 10px;
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.035);
}

.task-filter > span:first-child {
  color: rgba(255, 255, 255, 0.32);
  font-size: 10px;
}

.task-filter select {
  min-width: 0;
  flex: 1;
  appearance: none;
  border: none;
  outline: none;
  background: transparent;
  color: rgba(255, 255, 255, 0.78);
  font-size: 11px;
  cursor: pointer;
}

.task-time {
  flex-shrink: 0;
  color: rgba(255, 255, 255, 0.25);
  font-size: 9px;
}

.session-list {
  display: flex;
  max-height: 282px;
  flex-direction: column;
  gap: 5px;
  overflow-y: auto;
  padding: 2px 14px 10px;
  scrollbar-width: thin;
  scrollbar-color: rgba(255, 255, 255, 0.13) transparent;
}

.session-card {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 10px;
  padding: 10px;
  border: 1px solid transparent;
  border-radius: 9px;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
  transition: background 0.14s ease, border-color 0.14s ease;
}

.session-card:hover {
  background: rgba(255, 255, 255, 0.04);
}

.session-card.selected {
  border-color: rgba(0, 210, 255, 0.16);
  background: rgba(0, 210, 255, 0.075);
}

.session-icon {
  display: grid;
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  place-items: center;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.05);
  color: rgba(255, 255, 255, 0.35);
}

.session-card.selected .session-icon {
  background: rgba(0, 210, 255, 0.12);
  color: #62e4ff;
}

.session-card-body {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 3px;
}

.session-card-title {
  overflow: hidden;
  color: rgba(255, 255, 255, 0.82);
  font-size: 11px;
  font-weight: 560;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-card-meta,
.session-card-path {
  overflow: hidden;
  color: rgba(255, 255, 255, 0.3);
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-card-meta {
  display: flex;
  gap: 4px;
}

.session-card-path { color: rgba(255, 255, 255, 0.2); }

.session-arrow {
  flex-shrink: 0;
  color: rgba(255, 255, 255, 0.16);
  transition: transform 0.14s ease, color 0.14s ease;
}

.session-card:hover .session-arrow,
.session-card.selected .session-arrow {
  color: rgba(98, 228, 255, 0.55);
  transform: translateX(2px);
}

.history-panel-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.25);
  font-size: 9px;
}

.restore-button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px;
  border: 1px solid rgba(0, 210, 255, 0.2);
  border-radius: 7px;
  background: rgba(0, 210, 255, 0.13);
  color: #62e4ff;
  font-size: 10px;
  font-weight: 620;
  cursor: pointer;
}

.restore-button:hover:not(:disabled) {
  background: rgba(0, 210, 255, 0.2);
}

.restore-button:disabled {
  cursor: not-allowed;
  opacity: 0.35;
}

.active-session-chip {
  display: inline-flex;
  max-width: 210px;
  align-items: center;
  gap: 6px;
  overflow: hidden;
  color: rgba(98, 228, 255, 0.58);
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.active-session-dot { background: #62e4ff; }
</style>
