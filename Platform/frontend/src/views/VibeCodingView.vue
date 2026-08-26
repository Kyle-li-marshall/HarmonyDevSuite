<script setup lang="ts">
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import api, { getScenarioGroups, getProjects } from '../api'
import { isScenarioGroupVisible } from '../features/scenarios/availability'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElDialog } from 'element-plus/es/components/dialog/index'
import { useVibeChat } from '../composables/useVibeChat'
import {
  ArrowUp,
  ChatDotRound,
  CircleClose,
  FolderOpened,
  Loading,
  Plus,
  Refresh,
  Search,
  Setting,
  VideoPause,
} from '@element-plus/icons-vue'
import type { ScenarioGroup, Scenario } from '../types'

type VibeAgentType = 'deveco-coder' | 'opencode'

interface VibeAgentOption {
  id: VibeAgentType
  label: string
  available: boolean
}

interface VibeSession {
  session_id: string
  parent_session_id: string | null
  title: string
  agent_name: string
  created_at: number | null
  updated_at: number | null
}

interface ProjectOption {
  id: string
  name: string
  path: string
}

const router = useRouter()

const {
  messages,
  currentSessionId,
  sending,
  error: chatError,
  sendMessage,
  stopStreaming,
  clearConversation,
  loadConversation,
} = useVibeChat()

const targetPath = ref('')
const selectedAgentType = ref<VibeAgentType>('deveco-coder')
const availableAgents = ref<VibeAgentOption[]>([
  { id: 'deveco-coder', label: 'DevEco Code', available: true },
  { id: 'opencode', label: 'OpenCode', available: true },
])
const historyLoading = ref(false)
const historySessions = ref<VibeSession[]>([])

const searchQuery = ref('')
const userInput = ref('')
const selectedPermission = ref('read-write')
const selectedModel = ref('')
const modelList = ref<string[]>([])
const modelLoading = ref(false)
const projectList = ref<ProjectOption[]>([])
const customProjectPaths = ref<string[]>([])
const allProjects = computed(() => {
  const existing = new Set(projectList.value.map(p => p.path))
  const customs: ProjectOption[] = customProjectPaths.value
    .filter(p => !existing.has(p))
    .map((p, i) => ({ id: `custom-${i}`, name: p.split('/').pop() || p, path: p }))
  return [...projectList.value, ...customs]
})
const selectedProjectPath = ref('')
const scenarioGroups = ref<ScenarioGroup[]>([])

const folderPickerVisible = ref(false)
const browsePath = ref('')
const browseItems = ref<{ name: string; path: string; is_dir: boolean }[]>([])
const browseParent = ref('')
const browseLoading = ref(false)
const messageListRef = ref<HTMLElement | null>(null)

const hasMessages = computed(() => messages.value.length > 0)

const isCustomPath = computed(() =>
  selectedProjectPath.value &&
  !allProjects.value.some(p => p.path === selectedProjectPath.value),
)

function loadCustomPaths() {
  try {
    const raw = localStorage.getItem('vibe_custom_paths')
    if (raw) customProjectPaths.value = JSON.parse(raw)
  } catch {}
}

function saveCustomPath(path: string) {
  if (!path || customProjectPaths.value.includes(path)) return
  customProjectPaths.value = [path, ...customProjectPaths.value].slice(0, 20)
  localStorage.setItem('vibe_custom_paths', JSON.stringify(customProjectPaths.value))
}

const allScenarios = computed<Scenario[]>(() =>
  scenarioGroups.value
    .filter(group => isScenarioGroupVisible(group.group))
    .flatMap(group => group.scenarios)
    .slice(0, 12),
)

interface ProjectGroup {
  name: string
  path: string
}

const projectGroups = computed<ProjectGroup[]>(() =>
  allProjects.value.map(p => ({ name: p.name, path: p.path })),
)

interface FlatSession {
  session: VibeSession
}

const filteredSessions = computed<FlatSession[]>(() => {
  const q = searchQuery.value.toLowerCase().trim()
  return historySessions.value
    .filter(s => !q || (s.title || '').toLowerCase().includes(q))
    .map(session => ({ session }))
})

function applyAgentState(data: any) {
  if (Array.isArray(data.available_agents)) {
    availableAgents.value = data.available_agents
  }
  if (data.agent_type === 'deveco-coder' || data.agent_type === 'opencode') {
    selectedAgentType.value = data.agent_type
  }
}

function formatRelativeTime(value: number | string | null): string {
  if (!value) return ''
  const date = typeof value === 'number' ? new Date(value) : new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const now = Date.now()
  const diff = now - date.getTime()
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days} 天前`
  return date.toLocaleDateString()
}

async function loadHistory() {
  if (historyLoading.value) return
  historyLoading.value = true
  try {
    const res = await api.get('/vibe-coding/history', {
      params: { agent_type: selectedAgentType.value },
    })
    historySessions.value = res.data.tasks || []
  } catch {
    historySessions.value = []
  } finally {
    historyLoading.value = false
  }
}

async function loadProjectList() {
  try {
    const res = await getProjects()
    projectList.value = res.data.map((p: any) => ({
      id: p.id,
      name: p.name,
      path: p.path,
    }))
  } catch {
    projectList.value = []
  }
}

async function loadScenarioGroups() {
  try {
    const res = await getScenarioGroups()
    scenarioGroups.value = res.data
  } catch {
    scenarioGroups.value = []
  }
}

function autoGrowTextarea(e: Event) {
  const el = e.target as HTMLTextAreaElement
  el.style.height = 'auto'
  const maxH = 210 // ~10 lines at 21px line-height
  const h = Math.min(el.scrollHeight, maxH)
  el.style.height = h + 'px'
  el.style.overflowY = el.scrollHeight > maxH ? 'auto' : 'hidden'
}

function handleSend() {
  if (!userInput.value.trim() || sending.value) return
  if (!selectedProjectPath.value) {
    ElMessage.warning('请先选择项目')
    return
  }
  const text = userInput.value
  userInput.value = ''
  // reset textarea height after send
  nextTick(() => {
    document.querySelectorAll<HTMLTextAreaElement>('.chat-input-textarea').forEach(el => {
      el.style.height = 'auto'
    })
  })
  sendMessage(
    text,
    selectedProjectPath.value,
    selectedAgentType.value,
    selectedModel.value || undefined,
  )
}

function startNewConversation() {
  clearConversation()
}

async function restoreSession(session: VibeSession) {
  await loadConversation(session.session_id, selectedAgentType.value)
}

async function selectFolder() {
  await browseTo('')
  folderPickerVisible.value = true
}

async function browseTo(path: string) {
  browseLoading.value = true
  try {
    const res = await api.get('/projects/browse', { params: { path } })
    browsePath.value = res.data.current || ''
    browseItems.value = res.data.items || []
    browseParent.value = res.data.parent || ''
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '无法访问路径')
  } finally {
    browseLoading.value = false
  }
}

function goUp() {
  if (!browseParent.value) return
  if (browseParent.value === '__root__') {
    browseTo('')
  } else {
    browseTo(browseParent.value)
  }
}

function selectFolderAndClose(path: string) {
  if (path) {
    selectedProjectPath.value = path
    targetPath.value = path
    saveCustomPath(path)
  }
  folderPickerVisible.value = false
}

async function loadModels(agentType: string) {
  modelLoading.value = true
  try {
    const res = await api.get(`/vibe-coding/models/${agentType}`)
    modelList.value = res.data.models || []
    if (modelList.value.length && !modelList.value.includes(selectedModel.value)) {
      selectedModel.value = ''
    }
  } catch {
    modelList.value = []
  } finally {
    modelLoading.value = false
  }
}

async function switchAgent(agent: VibeAgentOption) {
  if (!agent.available) return
  if (selectedAgentType.value === agent.id) return
  selectedAgentType.value = agent.id
  clearConversation()
  selectedModel.value = ''
  await Promise.all([loadModels(agent.id), loadHistory()])
}

function navigateToSettings() {
  router.push({ name: 'config' })
}

function useScenario(s: Scenario) {
  const lines: string[] = []
  lines.push(`请使用「${s.name}」场景能力帮我处理。`)
  if (s.description) lines.push(`场景说明：${s.description}`)
  lines.push('')
  const inputs = s.inputs || []
  if (inputs.length) {
    lines.push('请提供以下信息：')
    for (const key of inputs) {
      const label = inputLabelMap[key] || key
      lines.push(`- ${label}：[请填入${inputPlaceholder(key)}]`)
    }
  } else {
    lines.push('请描述你的具体需求：')
  }
  if (s.hint) {
    lines.push('')
    lines.push(`注意：${s.hint}`)
  }
  userInput.value = lines.join('\n')
  nextTick(() => {
    const el = document.querySelector<HTMLTextAreaElement>('.chat-input-textarea')
    if (el) {
      el.focus()
      // select the first placeholder
      const match = el.value.match(/\[请填入.*?\]/)
      if (match) {
        el.setSelectionRange(match.index!, match.index! + match[0].length)
      } else {
        const len = el.value.length
        el.setSelectionRange(len, len)
      }
      el.style.height = 'auto'
      el.style.height = Math.min(el.scrollHeight, 210) + 'px'
    }
  })
}

function inputPlaceholder(key: string): string {
  const hints: Record<string, string> = {
    figma_url: 'Figma设计文件链接',
    figma_design: 'Figma设计文件链接',
    shell_project: '目标壳工程路径',
    appfreeze_log: 'appfreeze日志文件路径',
    heap_snapshot: 'heap snapshot文件路径',
    cppcrash_log: 'cppcrash日志文件路径',
    js_crash_log: 'js_crash日志文件路径',
    native_memory_data: 'Native内存数据文件路径',
    app_package: '应用包名',
    cold_start_trace: '冷启动trace文件路径',
    trace_file: 'trace文件路径',
    android_project: '安卓工程路径',
    android_app: '安卓应用路径',
    harmony_app: '鸿蒙应用路径',
    harmony_project: '鸿蒙工程路径',
    prd: 'PRD文档路径或内容',
    design: '设计稿路径或链接',
    kmp_project: 'KMP工程路径',
    android_reference_screenshot: '安卓参考截图路径',
    test_cases: '测试用例文件路径',
    requirement_description: '需求描述',
  }
  return hints[key] || key
}

const inputLabelMap: Record<string, string> = {
  figma_url: 'Figma链接',
  figma_design: 'Figma设计',
  shell_project: '壳工程',
  appfreeze_log: 'AppFreeze日志',
  heap_snapshot: 'Heap Snapshot',
  cppcrash_log: 'CPP Crash日志',
  js_crash_log: 'JS Crash日志',
  native_memory_data: 'Native内存数据',
  app_package: '应用包名',
  cold_start_trace: '冷启动Trace',
  trace_file: 'Trace文件',
  android_project: '安卓工程',
  android_app: '安卓应用',
  harmony_app: '鸿蒙应用',
  harmony_project: '鸿蒙工程',
  prd: 'PRD',
  design: '设计稿',
  kmp_project: 'KMP工程',
  android_reference_screenshot: '安卓参考截图',
  test_cases: '测试用例',
  requirement_description: '需求描述',
}

watch(() => messages.value.length, () => {
  nextTick(() => {
    if (messageListRef.value) {
      messageListRef.value.scrollTop = messageListRef.value.scrollHeight
    }
  })
})

watch(() => messages.value[messages.value.length - 1]?.content, () => {
  nextTick(() => {
    if (messageListRef.value) {
      messageListRef.value.scrollTop = messageListRef.value.scrollHeight
    }
  })
})

onMounted(async () => {
  loadCustomPaths()
  await Promise.all([
    loadScenarioGroups(),
    loadProjectList(),
    loadModels(selectedAgentType.value),
    loadHistory(),
  ])
  try {
    const res = await api.get('/vibe-coding/status')
    applyAgentState(res.data)
    targetPath.value = res.data.default_target_path || ''
  } catch {}
})
</script>

<template>
  <div class="vibe-layout">
    <!-- Top bar: agent switcher -->
    <header class="vibe-topbar">
      <div class="flex items-center gap-2.5 flex-shrink-0">
        <span class="vibe-brand">VibeCoding</span>
        <div class="agent-switcher">
          <button
            v-for="agent in availableAgents"
            :key="agent.id"
            :class="[
              'agent-option',
              {
                active: selectedAgentType === agent.id,
              },
            ]"
            :disabled="!agent.available"
            :title="agent.available ? `切换到 ${agent.label}` : `${agent.label} 未安装`"
            @click="switchAgent(agent)"
          >
            <span class="agent-status-dot" />
            {{ agent.label }}
          </button>
        </div>
      </div>
      <div class="flex-1" />
    </header>

    <!-- Body: sidebar + main -->
    <div class="vibe-body">
      <!-- Left sidebar -->
      <aside class="vibe-sidebar">
        <!-- Top: new conversation + search -->
        <div class="sidebar-top">
          <button class="new-conversation-btn" @click="startNewConversation">
            <el-icon :size="14"><Plus /></el-icon>
            新对话
          </button>
          <div class="search-box">
            <el-icon :size="13" class="search-icon"><Search /></el-icon>
            <input
              v-model="searchQuery"
              type="text"
              placeholder="搜索历史对话"
              class="search-input"
            />
          </div>
        </div>

        <!-- Project groups -->
        <div class="sidebar-section">
          <div class="section-title">项目</div>
          <div v-if="!projectGroups.length" class="empty-hint">暂无项目</div>
          <div v-else class="project-list">
            <div
              v-for="project in projectGroups"
              :key="project.path"
              class="project-item"
              :title="project.path"
            >
              <el-icon :size="14" class="text-white/30"><FolderOpened /></el-icon>
              <div class="project-info">
                <span class="project-name">{{ project.name }}</span>
                <span class="project-meta">{{ project.path }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- History sessions -->
        <div class="sidebar-section sidebar-history">
          <div class="section-title">
            历史对话
            <button
              class="refresh-btn"
              :disabled="historyLoading"
              title="刷新历史"
              @click="loadHistory"
            >
              <el-icon :size="12" :class="{ 'animate-spin': historyLoading }"><Refresh /></el-icon>
            </button>
          </div>
          <div v-if="historyLoading && !filteredSessions.length" class="section-loading">
            <el-icon class="animate-spin" :size="14"><Loading /></el-icon>
            加载中...
          </div>
          <div v-else-if="!filteredSessions.length" class="empty-hint">
            <el-icon :size="18" class="text-white/15"><ChatDotRound /></el-icon>
            暂无历史对话
          </div>
          <div v-else class="session-list">
            <button
              v-for="item in filteredSessions"
              :key="item.session.session_id"
              :class="['session-item', { active: currentSessionId === item.session.session_id }]"
              @click="restoreSession(item.session)"
            >
              <el-icon :size="13" class="session-icon"><ChatDotRound /></el-icon>
              <div class="session-info">
                <span class="session-title">{{ item.session.title }}</span>
                <span class="session-time">{{ formatRelativeTime(item.session.updated_at) }}</span>
              </div>
            </button>
          </div>
        </div>

        <!-- Settings at bottom -->
        <div class="sidebar-bottom">
          <button class="settings-btn" @click="navigateToSettings">
            <el-icon :size="14"><Setting /></el-icon>
            设置
          </button>
        </div>
      </aside>

      <!-- Right main area -->
      <main class="vibe-main">
        <!-- Welcome screen (no messages) -->
        <div v-if="!hasMessages" class="welcome-screen">
          <h1 class="welcome-title">我们应该做些什么？</h1>

          <!-- Input box -->
          <div class="input-container">
            <div class="input-box">
              <select v-model="selectedPermission" class="permission-select" title="权限">
                <option value="read-only">只读</option>
                <option value="read-write">读写</option>
                <option value="full-access">完全访问</option>
              </select>
              <textarea
                v-model="userInput"
                class="message-input chat-input-textarea"
                placeholder="随心输入"
                rows="1"
                @keydown.enter.exact.prevent="handleSend"
                @input="autoGrowTextarea"
              ></textarea>
              <select v-model="selectedModel" class="model-select" title="模型" :disabled="modelLoading">
                <option value="">{{ modelLoading ? '加载中...' : '默认模型' }}</option>
                <option v-for="m in modelList" :key="m" :value="m">{{ m }}</option>
              </select>
              <button
                class="send-button"
                :disabled="!userInput.trim() || sending"
                @click="handleSend"
              >
                <el-icon :size="16"><ArrowUp /></el-icon>
              </button>
            </div>
            <div class="project-management">
              <span class="project-label">当前项目</span>
              <select v-model="selectedProjectPath" class="project-select">
                <option value="">选择项目...</option>
                <option v-if="isCustomPath" :value="selectedProjectPath">{{ selectedProjectPath }}</option>
                <option v-for="p in allProjects" :key="p.id" :value="p.path">
                  {{ p.name }}（{{ p.path }}）
                </option>
              </select>
              <button class="browse-btn" title="浏览其他路径" @click="selectFolder">
                <el-icon :size="12"><FolderOpened /></el-icon>
              </button>
            </div>
          </div>

          <!-- Chat error -->
          <div v-if="chatError" class="welcome-error">
            <el-icon :size="20" class="text-red-400/60"><CircleClose /></el-icon>
            <span>{{ chatError }}</span>
          </div>

          <!-- Scenario cards -->
          <div class="scenario-section">
            <div class="scenario-header">
              <span>Suite 功能场景</span>
              <button class="see-all-btn" @click="router.push({ name: 'scenarios' })">查看全部 →</button>
            </div>
            <div class="scenario-grid">
              <div
                v-for="s in allScenarios"
                :key="s.id"
                class="scenario-card"
                @click="useScenario(s)"
              >
                <span class="scenario-icon" :style="{ background: s.color + '15', color: s.color }">{{ s.icon }}</span>
                <div class="scenario-card-body">
                  <span class="scenario-name">{{ s.name }}</span>
                  <span class="scenario-desc">{{ s.description }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Chat view (has messages) -->
        <div v-else class="chat-view">
          <!-- Message list -->
          <div ref="messageListRef" class="message-list">
            <div
              v-for="msg in messages"
              :key="msg.id"
              :class="['message-row', msg.role]"
            >
              <div :class="['message-bubble', msg.role]">
                <div class="message-content">{{ msg.content }}</div>
                <div v-if="msg.streaming" class="streaming-indicator">
                  <span class="dot" />
                  <span class="dot" />
                  <span class="dot" />
                </div>
              </div>
            </div>
            <div v-if="chatError" class="chat-error-banner">
              <el-icon :size="14" class="text-red-400/60"><CircleClose /></el-icon>
              <span>{{ chatError }}</span>
            </div>
          </div>

          <!-- Bottom input bar -->
          <div class="chat-input-bar">
            <div class="input-box">
              <select v-model="selectedPermission" class="permission-select" title="权限">
                <option value="read-only">只读</option>
                <option value="read-write">读写</option>
                <option value="full-access">完全访问</option>
              </select>
              <textarea
                v-model="userInput"
                class="message-input chat-input-textarea"
                placeholder="随心输入"
                :disabled="sending"
                rows="1"
                @keydown.enter.exact.prevent="handleSend"
                @input="autoGrowTextarea"
              ></textarea>
              <select v-model="selectedModel" class="model-select" title="模型" :disabled="modelLoading">
                <option value="">{{ modelLoading ? '加载中...' : '默认模型' }}</option>
                <option v-for="m in modelList" :key="m" :value="m">{{ m }}</option>
              </select>
              <button
                v-if="sending"
                class="stop-button"
                title="停止生成"
                @click="stopStreaming"
              >
                <el-icon :size="14"><VideoPause /></el-icon>
              </button>
              <button
                v-else
                class="send-button"
                :disabled="!userInput.trim()"
                @click="handleSend"
              >
                <el-icon :size="16"><ArrowUp /></el-icon>
              </button>
            </div>
            <div class="chat-input-meta">
              <span class="project-label">当前项目</span>
              <select v-model="selectedProjectPath" class="project-select-sm">
                <option value="">选择项目...</option>
                <option v-if="isCustomPath" :value="selectedProjectPath">{{ selectedProjectPath }}</option>
                <option v-for="p in allProjects" :key="p.id" :value="p.path">
                  {{ p.name }}（{{ p.path }}）
                </option>
              </select>
              <button class="browse-btn" title="浏览其他路径" @click="selectFolder">
                <el-icon :size="12"><FolderOpened /></el-icon>
              </button>
            </div>
          </div>
        </div>
      </main>
    </div>

    <!-- Folder Picker Dialog -->
    <ElDialog
      v-model="folderPickerVisible"
      title="选择项目目录"
      width="560px"
      :close-on-click-modal="false"
      append-to-body
      class="folder-picker-dialog"
    >
      <div v-loading="browseLoading" class="folder-picker">
        <div class="folder-picker-bar">
          <el-button size="small" :icon="ArrowUp" @click="goUp" :disabled="!browseParent" text />
          <span class="folder-picker-path">{{ browsePath || '我的电脑' }}</span>
        </div>
        <div class="folder-picker-list">
          <div
            v-if="browseParent"
            class="folder-picker-item folder-picker-parent"
            @click="goUp"
          >
            <el-icon :size="14"><FolderOpened /></el-icon>
            <span>..</span>
          </div>
          <div
            v-for="item in browseItems"
            :key="item.path"
            class="folder-picker-item"
            :class="{ active: browsePath === item.path }"
            @click="browseTo(item.path)"
          >
            <el-icon :size="14"><FolderOpened /></el-icon>
            <span>{{ item.name }}</span>
          </div>
          <div v-if="browseItems.length === 0 && !browseLoading" class="folder-picker-empty">
            无子目录
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="folderPickerVisible = false">取消</el-button>
        <el-button type="primary" :disabled="!browsePath" @click="selectFolderAndClose(browsePath)">
          选择此目录
        </el-button>
      </template>
    </ElDialog>
  </div>
</template>

<style scoped>
.vibe-layout {
  display: flex;
  height: 100%;
  flex-direction: column;
  background: #1a1a2e;
}

/* ── Top bar ── */
.vibe-topbar {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 12px;
  padding: 10px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  background: #0f0f1e;
}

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
  transition: color 0.15s ease, background 0.15s ease;
}

.agent-option:hover:not(:disabled) {
  color: rgba(255, 255, 255, 0.78);
  background: rgba(255, 255, 255, 0.055);
}

.agent-option.active {
  color: #dffaff;
  background: rgba(0, 210, 255, 0.14);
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

.server-live-dot {
  width: 5px;
  height: 5px;
  flex-shrink: 0;
  border-radius: 50%;
  background: #31d98b;
}

/* ── Body ── */
.vibe-body {
  display: flex;
  flex: 1;
  min-height: 0;
}

/* ── Sidebar ── */
.vibe-sidebar {
  display: flex;
  width: 260px;
  flex-shrink: 0;
  flex-direction: column;
  border-right: 1px solid rgba(255, 255, 255, 0.06);
  background: #13132a;
}

.sidebar-top {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 12px 8px;
}

.new-conversation-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 8px 12px;
  border: 1px solid rgba(0, 210, 255, 0.2);
  border-radius: 8px;
  background: rgba(0, 210, 255, 0.1);
  color: #62e4ff;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease;
}

.new-conversation-btn:hover {
  background: rgba(0, 210, 255, 0.18);
  border-color: rgba(0, 210, 255, 0.3);
}

.search-box {
  position: relative;
  display: flex;
  align-items: center;
}

.search-icon {
  position: absolute;
  left: 8px;
  color: rgba(255, 255, 255, 0.25);
  pointer-events: none;
}

.search-input {
  width: 100%;
  padding: 6px 8px 6px 26px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.03);
  color: rgba(255, 255, 255, 0.8);
  font-size: 11px;
  outline: none;
  transition: border-color 0.15s ease;
}

.search-input::placeholder {
  color: rgba(255, 255, 255, 0.25);
}

.search-input:focus {
  border-color: rgba(0, 210, 255, 0.25);
}

.sidebar-section {
  padding: 8px 12px;
}

.section-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
  color: rgba(255, 255, 255, 0.35);
  font-size: 10px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.refresh-btn {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: rgba(255, 255, 255, 0.25);
  cursor: pointer;
}

.refresh-btn:hover:not(:disabled) {
  color: #62e4ff;
}

.refresh-btn:disabled {
  opacity: 0.4;
}

.section-loading {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 0;
  color: rgba(255, 255, 255, 0.25);
  font-size: 11px;
}

.empty-hint {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 12px 0;
  color: rgba(255, 255, 255, 0.2);
  font-size: 11px;
  text-align: center;
}

.load-history-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border: 1px solid rgba(0, 210, 255, 0.15);
  border-radius: 6px;
  background: rgba(0, 210, 255, 0.05);
  color: #62e4ff;
  font-size: 10px;
  cursor: pointer;
  transition: background 0.15s ease;
}

.load-history-btn:hover {
  background: rgba(0, 210, 255, 0.12);
}

.project-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.project-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 6px;
  cursor: default;
  transition: background 0.14s ease;
}

.project-item:hover {
  background: rgba(255, 255, 255, 0.04);
}

.project-info {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 1px;
}

.project-name {
  overflow: hidden;
  color: rgba(255, 255, 255, 0.75);
  font-size: 11px;
  font-weight: 550;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.project-meta {
  color: rgba(255, 255, 255, 0.25);
  font-size: 9px;
}

.sidebar-history {
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  overflow: hidden;
}

.session-list {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  overflow-y: auto;
  scrollbar-width: thin;
  scrollbar-color: rgba(255, 255, 255, 0.1) transparent;
}

.session-item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  width: 100%;
  padding: 7px 8px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
  transition: background 0.14s ease, border-color 0.14s ease;
}

.session-item:hover {
  background: rgba(255, 255, 255, 0.04);
}

.session-item.active {
  border-color: rgba(0, 210, 255, 0.16);
  background: rgba(0, 210, 255, 0.075);
}

.session-icon {
  flex-shrink: 0;
  margin-top: 1px;
  color: rgba(255, 255, 255, 0.25);
}

.session-item.active .session-icon {
  color: #62e4ff;
}

.session-info {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 2px;
}

.session-title {
  overflow: hidden;
  color: rgba(255, 255, 255, 0.7);
  font-size: 11px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-item.active .session-title {
  color: rgba(255, 255, 255, 0.9);
}

.session-time {
  color: rgba(255, 255, 255, 0.2);
  font-size: 9px;
}

.sidebar-bottom {
  flex-shrink: 0;
  padding: 8px 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.settings-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 7px 8px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: rgba(255, 255, 255, 0.4);
  font-size: 11px;
  cursor: pointer;
  transition: background 0.14s ease, color 0.14s ease;
}

.settings-btn:hover {
  background: rgba(255, 255, 255, 0.04);
  color: rgba(255, 255, 255, 0.7);
}

/* ── Main area ── */
.vibe-main {
  position: relative;
  display: flex;
  flex: 1;
  min-width: 0;
  flex-direction: column;
  overflow: hidden;
}

/* ── Welcome screen ── */
.welcome-screen {
  display: flex;
  height: 100%;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  padding-top: 10vh;
  overflow-y: auto;
  scrollbar-width: thin;
  scrollbar-color: rgba(255, 255, 255, 0.1) transparent;
}

.welcome-title {
  margin-bottom: 28px;
  color: rgba(255, 255, 255, 0.9);
  font-size: 28px;
  font-weight: 800;
  letter-spacing: 0.02em;
  text-align: center;
}

/* ── Input box (shared) ── */
.input-container {
  display: flex;
  width: 100%;
  max-width: 680px;
  flex-direction: column;
  gap: 10px;
}

.input-box {
  display: flex;
  align-items: flex-end;
  gap: 6px;
  padding: 6px 6px 6px 12px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.04);
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.input-box:focus-within {
  border-color: rgba(0, 210, 255, 0.25);
  box-shadow: 0 0 0 3px rgba(0, 210, 255, 0.06);
}

.permission-select,
.model-select {
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  border: none;
  outline: none;
  background: transparent;
  color: rgba(255, 255, 255, 0.5);
  font-size: 12px;
  cursor: pointer;
  appearance: auto;
}

.permission-select:hover,
.model-select:hover {
  color: rgba(255, 255, 255, 0.7);
}

.permission-select option,
.model-select option {
  background: #1a1a2e;
  color: rgba(255, 255, 255, 0.8);
}

.message-input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  color: rgba(255, 255, 255, 0.85);
  font-size: 14px;
  resize: none;
  overflow-y: auto;
  max-height: 210px;
  line-height: 1.5;
  font-family: inherit;
  padding: 4px 0;
}

.message-input::placeholder {
  color: rgba(255, 255, 255, 0.25);
}

.message-input:disabled {
  opacity: 0.5;
}

.send-button {
  display: grid;
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  place-items: center;
  border: none;
  border-radius: 10px;
  background: rgba(0, 210, 255, 0.15);
  color: #62e4ff;
  cursor: pointer;
  transition: background 0.15s ease, opacity 0.15s ease;
}

.send-button:hover:not(:disabled) {
  background: rgba(0, 210, 255, 0.25);
}

.send-button:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.stop-button {
  display: grid;
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  place-items: center;
  border: none;
  border-radius: 10px;
  background: rgba(239, 68, 68, 0.2);
  color: #f87171;
  cursor: pointer;
  transition: background 0.15s ease;
}

.stop-button:hover {
  background: rgba(239, 68, 68, 0.3);
}

/* ── Project management ── */
.project-management {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 4px;
}

.project-label {
  flex-shrink: 0;
  color: rgba(255, 255, 255, 0.3);
  font-size: 11px;
}

.project-select {
  flex: 1;
  min-width: 0;
  padding: 5px 8px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.03);
  color: rgba(255, 255, 255, 0.7);
  font-size: 12px;
  outline: none;
  cursor: pointer;
  appearance: auto;
  transition: border-color 0.15s ease;
}

.project-select:hover {
  border-color: rgba(255, 255, 255, 0.15);
}

.project-select option {
  background: #1a1a2e;
  color: rgba(255, 255, 255, 0.8);
}

.project-select-sm {
  padding: 4px 6px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.03);
  color: rgba(255, 255, 255, 0.6);
  font-size: 11px;
  outline: none;
  cursor: pointer;
  appearance: auto;
}

.project-select-sm option {
  background: #1a1a2e;
}

.browse-btn {
  display: grid;
  flex-shrink: 0;
  width: 28px;
  height: 28px;
  place-items: center;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.03);
  color: rgba(255, 255, 255, 0.4);
  cursor: pointer;
  transition: all 0.15s ease;
}

.browse-btn:hover {
  border-color: rgba(0, 210, 255, 0.2);
  color: #62e4ff;
}

/* ── Error ── */
.welcome-error {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(239, 68, 68, 0.08);
  color: rgba(239, 68, 68, 0.7);
  font-size: 12px;
}

/* ── Scenario cards ── */
.scenario-section {
  width: 100%;
  max-width: 680px;
  margin-top: 40px;
  padding-bottom: 40px;
}

.scenario-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  color: rgba(255, 255, 255, 0.5);
  font-size: 13px;
  font-weight: 600;
}

.see-all-btn {
  border: none;
  background: transparent;
  color: rgba(0, 210, 255, 0.6);
  font-size: 11px;
  cursor: pointer;
  transition: color 0.15s ease;
}

.see-all-btn:hover {
  color: #62e4ff;
}

.scenario-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 8px;
}

.scenario-card {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.02);
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease;
}

.scenario-card:hover {
  background: rgba(255, 255, 255, 0.05);
  border-color: rgba(0, 210, 255, 0.15);
}

.scenario-icon {
  display: grid;
  flex-shrink: 0;
  width: 28px;
  height: 28px;
  place-items: center;
  border-radius: 6px;
  font-size: 14px;
  line-height: 1;
}

.scenario-card-body {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 2px;
}

.scenario-name {
  overflow: hidden;
  color: rgba(255, 255, 255, 0.75);
  font-size: 11px;
  font-weight: 550;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.scenario-desc {
  display: -webkit-box;
  overflow: hidden;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  color: rgba(255, 255, 255, 0.3);
  font-size: 10px;
  line-height: 1.4;
}

/* ── Chat view ── */
.chat-view {
  display: flex;
  height: 100%;
  flex-direction: column;
}

.message-list {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 16px;
  padding: 24px 24px 16px;
  overflow-y: auto;
  scrollbar-width: thin;
  scrollbar-color: rgba(255, 255, 255, 0.1) transparent;
}

.message-row {
  display: flex;
  flex-shrink: 0;
}

.message-row.user {
  justify-content: flex-end;
}

.message-row.assistant {
  justify-content: flex-start;
}

.message-bubble {
  max-width: 75%;
  padding: 12px 16px;
  border-radius: 14px;
  font-size: 13px;
  line-height: 1.6;
}

.message-bubble.user {
  background: rgba(0, 210, 255, 0.12);
  border: 1px solid rgba(0, 210, 255, 0.15);
  color: rgba(255, 255, 255, 0.9);
  border-bottom-right-radius: 4px;
}

.message-bubble.assistant {
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.85);
  border-bottom-left-radius: 4px;
}

.message-content {
  white-space: pre-wrap;
  word-break: break-word;
}

.streaming-indicator {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-left: 8px;
  vertical-align: middle;
}

.streaming-indicator .dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: rgba(0, 210, 255, 0.5);
  animation: streaming-dot 1.4s ease-in-out infinite;
}

.streaming-indicator .dot:nth-child(2) {
  animation-delay: 0.2s;
}

.streaming-indicator .dot:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes streaming-dot {
  0%, 60%, 100% {
    opacity: 0.3;
    transform: scale(0.8);
  }
  30% {
    opacity: 1;
    transform: scale(1);
  }
}

.chat-error-banner {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(239, 68, 68, 0.08);
  color: rgba(239, 68, 68, 0.6);
  font-size: 12px;
}

/* ── Chat input bar (bottom) ── */
.chat-input-bar {
  display: flex;
  flex-shrink: 0;
  flex-direction: column;
  gap: 8px;
  padding: 12px 24px 16px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.chat-input-bar .input-box {
  max-width: 100%;
}

.chat-input-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 4px;
}

/* ── Folder Picker Dialog ── */
.folder-picker-dialog :deep(.el-dialog__body) {
  padding: 0 16px;
}
.folder-picker {
  min-height: 300px;
}
.folder-picker-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}
.folder-picker-path {
  flex: 1;
  font-family: monospace;
  font-size: 12px;
  color: #999;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.folder-picker-list {
  border: 1px solid #2a2a3e;
  border-radius: 8px;
  max-height: 350px;
  overflow-y: auto;
}
.folder-picker-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  cursor: pointer;
  transition: background 0.15s;
  border-bottom: 1px solid #1e1e30;
  font-size: 13px;
  color: #ccc;
}
.folder-picker-item:hover {
  background: #1e1e30;
}
.folder-picker-item.active {
  background: #1a2845;
  color: #6ea8fe;
}
.folder-picker-parent {
  color: #666;
  font-style: italic;
}
.folder-picker-empty {
  padding: 32px 0;
  text-align: center;
  font-size: 12px;
  color: #555;
}
</style>
