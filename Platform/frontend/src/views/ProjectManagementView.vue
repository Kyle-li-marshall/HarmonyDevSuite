<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Delete, Edit, Search, FolderOpened, Refresh, DataLine, ArrowUp, Share, Loading, MoreFilled, View, Upload, Document, CaretRight, Monitor } from '@element-plus/icons-vue'

interface Project {
  id: string
  name: string
  path: string
  workspace_path: string
  description: string
  app_type: string
  project_category: string
  composition: any | null
  function_tree: any | null
  function_tree_status: string
  function_tree_task_id: string | null
  created_at: number
  updated_at: number
}

const projects = ref<Project[]>([])
const loading = ref(true)
const searchQuery = ref('')
const dialogVisible = ref(false)
const editMode = ref(false)
const editingId = ref('')
const saving = ref(false)
const analyzingIds = ref<Set<string>>(new Set())
const treeGeneratingIds = ref<Set<string>>(new Set())
const router = useRouter()

// Tree viewer dialog
const treeViewerVisible = ref(false)
const treeViewerProject = ref<Project | null>(null)
const treeViewerData = ref<any>(null)
const treeEditing = ref(false)
const treeEditJson = ref('')

// Detect if the tree data is from the task output format (has "tree" array with L1-L5 levels)
// vs the _generate_function_tree format (has "modules", "summary")
const isTaskTreeFormat = computed(() => {
  const d = treeViewerData.value
  return d && Array.isArray(d.tree) && d.tree.length > 0
})

// Count nodes at each level (L1-L5)
const treeLevelCounts = computed(() => {
  const counts: Record<string, number> = { L1: 0, L2: 0, L3: 0, L4: 0, L5: 0 }
  if (!isTaskTreeFormat.value) return counts
  const countRecursive = (nodes: any[]) => {
    for (const node of nodes) {
      const lvl = node.level || ''
      if (lvl in counts) counts[lvl]++
      if (node.children?.length) countRecursive(node.children)
    }
  }
  countRecursive(treeViewerData.value.tree)
  return counts
})

// Tree node expansion state
const expandedTreeNodes = ref<Set<string>>(new Set())

function treeNodeKey(node: any, parentKey: string): string {
  return `${parentKey}/${node.name || ''}_${node.level || ''}`
}

function isTreeNodeExpanded(key: string): boolean {
  return expandedTreeNodes.value.has(key)
}

function toggleTreeNode(key: string) {
  if (expandedTreeNodes.value.has(key)) {
    expandedTreeNodes.value.delete(key)
  } else {
    expandedTreeNodes.value.add(key)
  }
}

// Reset tree node expansion state on data load (default: all collapsed)
watch(treeViewerData, () => {
  expandedTreeNodes.value = new Set()
})

// Import dialog
const importDialogVisible = ref(false)
const importProjectId = ref('')
const importJson = ref('')

// Workspace station detail drawer
const stationDrawerVisible = ref(false)
const stationProject = ref<Project | null>(null)
const stationFullscreen = ref(false)
const stationLoading = ref(false)
const stationProjectWs = ref<any>(null)
const stationExpandedScenarios = ref<Set<string>>(new Set())

function statusDotClass(s: string): string {
  return {
    running: 'bg-[var(--accent-cyan)] animate-pulse',
    completed: 'bg-[var(--accent-green)]',
    failed: 'bg-[var(--accent-red)]',
    cancelled: 'bg-gray-300',
    created: 'bg-[var(--accent-orange)]',
    paused: 'bg-gray-300',
  }[s] || 'bg-gray-300'
}

function statusLabel(s: string): string {
  return {
    running: '进行中',
    completed: '已完成',
    failed: '失败',
    cancelled: '已取消',
    created: '待开始',
    paused: '已暂停',
  }[s] || s
}

function agentLabel(agent: string): string {
  return {
    opencode: 'OpenCode',
    jiuwenswarm: 'JiuWen',
    deveco_coder: 'DevEco',
    deveco: 'DevEco',
    claude: 'Claude',
  }[agent] || agent
}

// Agent config viewer
const configViewerVisible = ref(false)
const configViewerTitle = ref('')
const configViewerContent = ref<string>('')

function viewAgentConfig(agent: any, scenarioId: string) {
  configViewerTitle.value = `${agent.label} 配置 — ${scenarioId}`
  if (agent.config) {
    if (typeof agent.config === 'string') {
      configViewerContent.value = agent.config
    } else {
      configViewerContent.value = JSON.stringify(agent.config, null, 2)
    }
  } else {
    configViewerContent.value = '（无配置文件）'
  }
  configViewerVisible.value = true
}

function toggleScenario(id: string) {
  if (stationExpandedScenarios.value.has(id)) {
    stationExpandedScenarios.value.delete(id)
  } else {
    stationExpandedScenarios.value.add(id)
  }
}

function formatDateTime(s: string | number | null): string {
  if (!s) return '-'
  try {
    // If it's a number (Unix timestamp in seconds)
    const ts = typeof s === 'number' ? s * 1000 : s
    return new Date(ts).toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
  } catch {
    return String(s)
  }
}

async function openStationDrawer(project: Project) {
  stationProject.value = project
  stationDrawerVisible.value = true
  stationFullscreen.value = false
  stationProjectWs.value = null
  stationExpandedScenarios.value = new Set()
  if (!project.workspace_path) {
    return
  }
  stationLoading.value = true
  try {
    const res = await axios.get(`/api/projects/${project.id}/workspace-station`)
    stationProjectWs.value = res.data
  } catch (e: any) {
    if (e?.response?.status === 400) {
      // workspace_path not bound — silently show empty state
    } else if (e?.response?.status === 404) {
      ElMessage.warning('项目空间站目录不存在')
    } else {
      ElMessage.error('加载空间站数据失败')
    }
  } finally {
    stationLoading.value = false
  }
}

// Action dropdown
const dropdownActions = ref<Record<string, boolean>>({})

// --- Polling for generating function tree tasks ---
let treePollTimer: ReturnType<typeof setInterval> | null = null
const treePollRetries: Record<string, number> = {}

async function pollGeneratingTrees() {
  const generating = projects.value.filter(p => p.function_tree_status === 'generating' && p.function_tree_task_id)
  if (generating.length === 0) return
  for (const proj of generating) {
    try {
      const res = await axios.get(`/api/tasks/${proj.function_tree_task_id}`)
      const status = res.data?.status
      const idx = projects.value.findIndex(p => p.id === proj.id)
      if (idx < 0) continue
      // Reset retry count on successful fetch
      treePollRetries[proj.id] = 0
      if (status === 'completed') {
        // Fetch the updated function tree from the sync endpoint
        try {
          const syncRes = await axios.post(`/api/projects/${proj.id}/generate-tree-sync`)
          projects.value[idx] = { ...projects.value[idx], ...syncRes.data }
        } catch {
          projects.value[idx].function_tree_status = 'generated'
        }
      } else if (status === 'failed' || status === 'cancelled') {
        projects.value[idx].function_tree_status = 'failed'
      }
      // For 'created', 'running', 'paused' — keep polling, do nothing
    } catch {
      // Task not found (404) — could be transient (task just created, server restarted)
      // Only mark as failed after 3 consecutive failures
      treePollRetries[proj.id] = (treePollRetries[proj.id] || 0) + 1
      if (treePollRetries[proj.id] >= 3) {
        const idx = projects.value.findIndex(p => p.id === proj.id)
        if (idx >= 0) {
          projects.value[idx].function_tree_status = 'failed'
        }
        delete treePollRetries[proj.id]
      }
    }
  }
}

function startTreePolling() {
  if (treePollTimer) return
  treePollTimer = setInterval(pollGeneratingTrees, 5000)
}

function stopTreePolling() {
  if (treePollTimer) {
    clearInterval(treePollTimer)
    treePollTimer = null
  }
}

const form = ref({
  name: '',
  path: '',
  workspace_path: '',
  description: '',
  app_type: 'HOS',
  project_category: 'source',
})

const filteredProjects = computed(() => {
  if (!searchQuery.value) return projects.value
  const q = searchQuery.value.toLowerCase()
  return projects.value.filter(p =>
    p.name.toLowerCase().includes(q) ||
    p.path.toLowerCase().includes(q) ||
    p.id.toLowerCase().includes(q) ||
    p.description.toLowerCase().includes(q)
  )
})

onMounted(async () => {
  await loadProjects()
  startTreePolling()
  pollPendingCompositions()
})

onUnmounted(() => {
  stopTreePolling()
  if (compositionPollTimer) { clearInterval(compositionPollTimer); compositionPollTimer = null }
})

async function loadProjects() {
  loading.value = true
  try {
    const res = await axios.get('/api/projects')
    projects.value = res.data
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

function openCreateDialog() {
  editMode.value = false
  editingId.value = ''
  form.value = { name: '', path: '', workspace_path: '', description: '', app_type: 'HOS', project_category: 'source' }
  dialogVisible.value = true
}

function openEditDialog(project: Project) {
  editMode.value = true
  editingId.value = project.id
  form.value = {
    name: project.name,
    path: project.path,
    workspace_path: project.workspace_path || '',
    description: project.description,
    app_type: project.app_type || 'HOS',
    project_category: project.project_category || 'source',
  }
  dialogVisible.value = true
}

// ── Folder picker dialog ──
const folderPickerVisible = ref(false)
const browsePath = ref('')
const browseItems = ref<{name: string; path: string; is_dir: boolean}[]>([])
const browseParent = ref('')
const browseLoading = ref(false)
const folderPickerTarget = ref<'path' | 'workspace_path'>('path')

async function selectFolder(target: 'path' | 'workspace_path' = 'path') {
  folderPickerTarget.value = target
  await browseTo('')
  folderPickerVisible.value = true
}

async function browseTo(path: string) {
  browseLoading.value = true
  try {
    const res = await axios.get('/api/projects/browse', { params: { path } })
    browsePath.value = res.data.current || ''
    browseItems.value = res.data.items || []
    browseParent.value = res.data.parent || ''
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '无法访问路径')
  } finally {
    browseLoading.value = false
  }
}

function selectAndClose(path: string) {
  if (folderPickerTarget.value === 'workspace_path') {
    form.value.workspace_path = path
  } else {
    form.value.path = path
    if (!form.value.name) {
      const parts = path.replace(/\\/g, '/').split('/')
      form.value.name = parts[parts.length - 1] || '未命名工程'
    }
  }
  folderPickerVisible.value = false
}

function goUp() {
  if (!browseParent.value) return
  if (browseParent.value === '__root__') {
    browseTo('')
  } else {
    browseTo(browseParent.value)
  }
}

async function saveProject() {
  if (!form.value.name.trim()) {
    ElMessage.warning('请输入工程名称')
    return
  }
  if (!form.value.path.trim()) {
    ElMessage.warning('请输入工程路径')
    return
  }

  saving.value = true
  try {
    if (editMode.value) {
      const oldPath = projects.value.find(p => p.id === editingId.value)?.path
      const newPath = form.value.path.trim()
      await axios.put(`/api/projects/${editingId.value}`, {
        name: form.value.name,
        path: newPath,
        workspace_path: form.value.workspace_path,
        description: form.value.description,
        app_type: form.value.app_type,
        project_category: form.value.project_category,
      })
      // If path changed, auto re-analyze composition
      if (oldPath !== newPath) {
        ElMessage.success('目录已更新，正在重新分析成分...')
        try {
          const res = await axios.post(`/api/projects/${editingId.value}/analyze`)
          const idx = projects.value.findIndex(p => p.id === editingId.value)
          if (idx >= 0) {
            projects.value[idx] = { ...projects.value[idx], ...res.data }
          }
          ElMessage.success('成分分析完成')
        } catch {
          ElMessage.warning('成分分析失败，请手动更新')
        }
      } else {
        ElMessage.success('更新成功')
      }
    } else {
      await axios.post('/api/projects', {
        name: form.value.name,
        path: form.value.path,
        workspace_path: form.value.workspace_path,
        description: form.value.description,
        app_type: form.value.app_type,
        project_category: form.value.project_category,
      })
      ElMessage.success('工程已添加，正在后台分析成分...')
    }
    dialogVisible.value = false
    await loadProjects()
    // 对 composition 尚未完成的工程启动轮询
    pollPendingCompositions()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || e?.message || '操作失败')
  } finally {
    saving.value = false
  }
}

async function deleteProject(project: Project) {
  try {
    await ElMessageBox.confirm(
      `确定删除工程"${project.name}"吗？`,
      '删除确认',
      {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        type: 'warning',
      },
    )
    await axios.delete(`/api/projects/${project.id}`)
    projects.value = projects.value.filter(p => p.id !== project.id)
    ElMessage.success('删除成功')
  } catch (e: any) {
    if (e !== 'cancel') {
      ElMessage.error(e?.response?.data?.detail || e?.message || '删除失败')
    }
  }
}

async function reAnalyze(project: Project) {
  analyzingIds.value.add(project.id)
  try {
    const res = await axios.post(`/api/projects/${project.id}/analyze`)
    const idx = projects.value.findIndex(p => p.id === project.id)
    if (idx >= 0) {
      projects.value[idx] = res.data
    }
    ElMessage.success('成分更新完成')
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || e?.message || '更新失败')
  } finally {
    analyzingIds.value.delete(project.id)
  }
}

// ── composition 后台分析轮询 ──
let compositionPollTimer: ReturnType<typeof setInterval> | null = null

function pollPendingCompositions() {
  const pending = projects.value.filter(p => !p.composition)
  if (pending.length === 0) return
  // 先标记为分析中
  pending.forEach(p => { analyzingIds.value.add(p.id) })
  if (compositionPollTimer) clearInterval(compositionPollTimer)
  compositionPollTimer = setInterval(async () => {
    try {
      const res = await axios.get('/api/projects')
      const list = res.data as Project[]
      let stillPending = 0
      for (const p of list) {
        if (p.composition) {
          const idx = projects.value.findIndex(x => x.id === p.id)
          if (idx >= 0 && !projects.value[idx].composition) {
            projects.value[idx] = { ...projects.value[idx], composition: p.composition }
            analyzingIds.value.delete(p.id)
          }
        } else {
          stillPending++
        }
      }
      if (stillPending === 0) {
        if (compositionPollTimer) { clearInterval(compositionPollTimer); compositionPollTimer = null }
      }
    } catch {
      // ignore
    }
  }, 3000)
}

async function generateTree(project: Project) {
  treeGeneratingIds.value.add(project.id)
  try {
    const res = await axios.post(`/api/projects/${project.id}/generate-tree`)
    const idx = projects.value.findIndex(p => p.id === project.id)
    if (idx >= 0) {
      projects.value[idx] = { ...projects.value[idx], ...res.data }
    }
    ElMessage.success('功能清单树任务已启动')
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || e?.message || '生成失败')
    // On failure, update status to failed
    const idx = projects.value.findIndex(p => p.id === project.id)
    if (idx >= 0) {
      projects.value[idx].function_tree_status = 'failed'
    }
  } finally {
    treeGeneratingIds.value.delete(project.id)
  }
}

function handleTreeCommand(project: Project, cmd: string) {
  if (cmd === 'generate') generateTree(project)
  else if (cmd === 'import') openImportDialog(project)
}

function goTaskPage(project: Project) {
  if (project.function_tree_task_id) {
    router.push(`/run/${project.function_tree_task_id}`)
  }
}

async function openTreeViewer(project: Project) {
  treeViewerProject.value = project
  treeViewerVisible.value = true
  treeEditing.value = false
  try {
    const res = await axios.get(`/api/projects/${project.id}/function-tree`)
    treeViewerData.value = res.data.function_tree
  } catch (e: any) {
    ElMessage.error('获取功能清单树失败')
  }
}

function startTreeEdit() {
  treeEditing.value = true
  treeEditJson.value = JSON.stringify(treeViewerData.value, null, 2)
}

function cancelTreeEdit() {
  treeEditing.value = false
}

async function saveTreeEdit() {
  if (!treeViewerProject.value) return
  try {
    const parsed = JSON.parse(treeEditJson.value)
    await axios.put(`/api/projects/${treeViewerProject.value.id}/function-tree`, {
      function_tree: parsed,
    })
    treeViewerData.value = parsed
    treeEditing.value = false
    // Update local data
    const idx = projects.value.findIndex(p => p.id === treeViewerProject.value!.id)
    if (idx >= 0) {
      projects.value[idx].function_tree = parsed
      projects.value[idx].function_tree_status = 'generated'
    }
    ElMessage.success('功能清单树已保存')
  } catch (e: any) {
    ElMessage.error('JSON 格式错误: ' + (e?.message || ''))
  }
}

function openImportDialog(project: Project) {
  importProjectId.value = project.id
  importJson.value = ''
  importDialogVisible.value = true
}

async function doImport() {
  try {
    const parsed = JSON.parse(importJson.value)
    await axios.post(`/api/projects/${importProjectId.value}/import-tree`, {
      function_tree: parsed,
    })
    const idx = projects.value.findIndex(p => p.id === importProjectId.value)
    if (idx >= 0) {
      projects.value[idx].function_tree = parsed
      projects.value[idx].function_tree_status = 'generated'
    }
    importDialogVisible.value = false
    ElMessage.success('功能清单树导入成功')
  } catch (e: any) {
    ElMessage.error('导入失败: ' + (e?.response?.data?.detail || e?.message || 'JSON 格式错误'))
  }
}

function formatDate(ts: number) {
  if (!ts) return '-'
  const d = new Date(ts * 1000)
  return d.toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function appTypeInfo(appType: string) {
  const map: Record<string, { label: string; bg: string; color: string }> = {
    'HOS': { label: 'HOS', bg: 'rgba(249, 115, 22, 0.12)', color: '#ea580c' },
    'AOS': { label: 'AOS', bg: 'rgba(34, 197, 94, 0.12)', color: '#16a34a' },
    'IOS': { label: 'iOS', bg: 'rgba(120, 120, 128, 0.12)', color: '#48484a' },
  }
  return map[appType] || map['HOS']
}

function frameworkInfo(fw: string) {
  const map: Record<string, { label: string; bg: string; color: string }> = {
    'HarmonyOS': { label: 'HarmonyOS', bg: 'rgba(249, 115, 22, 0.12)', color: '#ea580c' },
    'Android/Gradle': { label: 'Android', bg: 'rgba(34, 197, 94, 0.12)', color: '#16a34a' },
    'Node.js': { label: 'Node.js', bg: 'rgba(59, 130, 246, 0.12)', color: '#2563eb' },
    'unknown': { label: '未知', bg: 'rgba(156, 163, 175, 0.12)', color: '#6b7280' },
  }
  return map[fw] || map['unknown']
}

function langColor(lang: string) {
  const map: Record<string, string> = {
    'ArkTS/ETS': '#f97316',
    'TypeScript': '#3178c6',
    'JavaScript': '#f7df1e',
    'Java': '#ed8136',
    'Kotlin': '#7f52ff',
    'XML': '#0060af',
    'JSON': '#cbcb41',
    'JSON5': '#cbcb41',
    'Python': '#3776ab',
    'CSS': '#264de4',
    'SCSS': '#cc6699',
    'HTML': '#e34c26',
    'Markdown': '#6b7280',
  }
  return map[lang] || '#9ca3af'
}

// Languages to exclude from the "top 2" main display
const secondaryLangs = new Set(['Markdown', 'JSON', 'JSON5'])

function formatK(n: number) {
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K'
  return String(n)
}

// Top 2 primary languages (excluding Markdown/JSON/JSON5)
function topLanguages(comp: any) {
  if (!comp?.languages) return []
  return comp.languages.filter((item: any) => !secondaryLangs.has(item[0])).slice(0, 2)
}

// All languages sorted by file count
function allLanguages(comp: any) {
  if (!comp?.languages) return []
  return comp.languages
}
</script>

<template>
  <div class="h-full overflow-auto bg-[#f8f9fb]">
    <div class="max-w-[1400px] mx-auto px-8 py-6">
      <!-- Header -->
      <div class="flex items-center justify-between mb-6">
        <div>
          <h1 class="text-[20px] font-semibold text-[#1a1a2e] tracking-tight">工程管理</h1>
          <p class="text-[13px] text-[#9ca3af] mt-1">管理工程目录，分析工程成分</p>
        </div>
        <div class="flex items-center gap-3">
          <el-input
            v-model="searchQuery"
            placeholder="搜索工程..."
            :prefix-icon="Search"
            clearable
            class="!w-[240px]"
            :input-style="{ borderRadius: '8px' }"
          />
          <el-button
            :icon="Refresh"
            circle
            @click="loadProjects"
            class="!border-[#e5e7eb]"
          />
          <el-button
            type="primary"
            :icon="Plus"
            @click="openCreateDialog"
            class="!rounded-lg !shadow-sm"
          >
            添加工程
          </el-button>
        </div>
      </div>

      <!-- Stats cards -->
      <div class="grid grid-cols-4 gap-3 mb-5">
        <div class="bg-white rounded-xl border border-[#eef0f3] px-4 py-3">
          <div class="text-[11px] text-[#9ca3af] font-medium uppercase tracking-wide">工程总数</div>
          <div class="text-[22px] font-bold text-[#1a1a2e] mt-1">{{ projects.length }}</div>
        </div>
        <div class="bg-white rounded-xl border border-[#eef0f3] px-4 py-3">
          <div class="text-[11px] text-[#9ca3af] font-medium uppercase tracking-wide">HarmonyOS</div>
          <div class="text-[22px] font-bold text-[#ea580c] mt-1">{{ projects.filter(p => (p.app_type || 'HOS') === 'HOS').length }}</div>
        </div>
        <div class="bg-white rounded-xl border border-[#eef0f3] px-4 py-3">
          <div class="text-[11px] text-[#9ca3af] font-medium uppercase tracking-wide">Android</div>
          <div class="text-[22px] font-bold text-[#16a34a] mt-1">{{ projects.filter(p => p.app_type === 'AOS').length }}</div>
        </div>
        <div class="bg-white rounded-xl border border-[#eef0f3] px-4 py-3">
          <div class="text-[11px] text-[#9ca3af] font-medium uppercase tracking-wide">iOS</div>
          <div class="text-[22px] font-bold text-[#48484a] mt-1">{{ projects.filter(p => p.app_type === 'IOS').length }}</div>
        </div>
      </div>

      <!-- Table -->
      <div class="bg-white rounded-xl border border-[#eef0f3] shadow-[0_1px_3px_rgba(0,0,0,0.04)] overflow-hidden">
        <el-table
          :data="filteredProjects"
          v-loading="loading"
          style="width: 100%"
          border
          stripe
          :header-cell-style="{
            background: '#fafbfc',
            color: '#374151',
            fontSize: '12px',
            fontWeight: 600,
            letterSpacing: '0.03em',
          }"
          :cell-style="{ fontSize: '13px', color: '#374151' }"
          :row-class-name="() => 'project-row'"
        >
          <!-- Project ID -->
          <el-table-column prop="id" label="Project ID" width="170" resizable>
            <template #default="{ row }">
              <span class="font-mono text-[12px] text-[#6b7280] bg-[#f3f4f6] px-2 py-0.5 rounded">{{ row.id }}</span>
            </template>
          </el-table-column>

          <!-- Name -->
          <el-table-column prop="name" label="工程名称" min-width="200" resizable>
            <template #default="{ row }">
              <div class="flex items-center gap-2">
                <div class="w-7 h-7 rounded-lg flex items-center justify-center text-white text-[11px] font-bold flex-shrink-0"
                  :style="{ background: appTypeInfo(row.app_type || 'HOS').color }">
                  {{ row.name.charAt(0).toUpperCase() }}
                </div>
                <span class="font-semibold text-[#1a1a2e]">{{ row.name }}</span>
              </div>
            </template>
          </el-table-column>

          <!-- Function Tree -->
          <el-table-column label="功能清单树" width="110" resizable>
            <template #default="{ row }">
              <div class="flex items-center gap-1">
                <span
                  v-if="row.function_tree_status === 'generating'"
                  class="text-[11px] font-medium px-1.5 py-0.5 rounded text-blue-500 bg-blue-50"
                >生成中</span>
                <span
                  v-else-if="row.function_tree_status === 'generated'"
                  class="text-[11px] font-medium px-1.5 py-0.5 rounded text-green-600 bg-green-50"
                >已生成</span>
                <span
                  v-else-if="row.function_tree_status === 'failed'"
                  class="text-[11px] font-medium px-1.5 py-0.5 rounded text-red-500 bg-red-50"
                >生成失败</span>
                <span
                  v-else
                  class="text-[11px] font-medium px-1.5 py-0.5 rounded text-gray-400 bg-gray-50"
                >未生成</span>
                <el-icon
                  v-if="row.function_tree_status === 'generated'"
                  class="text-green-500 cursor-pointer hover:text-green-700"
                  :size="14"
                  @click="openTreeViewer(row)"
                >
                  <View />
                </el-icon>
              </div>
            </template>
          </el-table-column>

          <!-- App Type -->
          <el-table-column label="应用类型" width="100" resizable>
            <template #default="{ row }">
              <span
                class="inline-flex items-center px-2.5 py-1 rounded-md text-[11px] font-semibold"
                :style="{
                  background: appTypeInfo(row.app_type || 'HOS').bg,
                  color: appTypeInfo(row.app_type || 'HOS').color,
                }"
              >
                {{ appTypeInfo(row.app_type || 'HOS').label }}
              </span>
            </template>
          </el-table-column>

          <!-- Project Category -->
          <el-table-column label="工程类别" width="100" resizable>
            <template #default="{ row }">
              <span
                class="inline-flex items-center px-2.5 py-1 rounded-md text-[11px] font-semibold"
                :style="{
                  background: row.project_category === 'source' ? '#fef3c7' : '#dbeafe',
                  color: row.project_category === 'source' ? '#92400e' : '#1e40af',
                }"
              >
                {{ row.project_category === 'source' ? '源工程' : '转换工程' }}
              </span>
            </template>
          </el-table-column>

          <!-- Composition -->
          <el-table-column label="工程成分" min-width="260" resizable>
            <template #default="{ row }">
              <div v-if="row.composition" class="flex flex-wrap items-center gap-1.5">
                <!-- Module count -->
                <span v-if="row.composition.module_count > 0" class="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium" style="background: rgba(37, 99, 235, 0.08); color: #2563eb;">
                  {{ row.composition.module_count }} 模块
                </span>
                <!-- Top 2 primary languages -->
                <span
                  v-for="item in topLanguages(row.composition)"
                  :key="item[0]"
                  class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px]"
                  :style="{ background: langColor(item[0]) + '10', color: langColor(item[0]) }"
                >
                  <span class="w-1.5 h-1.5 rounded-full" :style="{ background: langColor(item[0]) }"></span>
                  {{ item[0] }} {{ item[1] }}
                </span>
                <!-- More — hover shows all languages with file count + line count -->
                <el-popover
                  placement="top"
                  :width="320"
                  trigger="hover"
                  popper-class="lang-popover"
                >
                  <template #reference>
                    <span class="inline-flex items-center px-1.5 py-0.5 rounded text-[11px] bg-gray-100 text-gray-500 cursor-pointer hover:bg-gray-200 transition-colors">
                      更多 {{ allLanguages(row.composition).length }}
                    </span>
                  </template>
                  <div class="text-[12px]">
                    <div class="flex items-center justify-between mb-2 pb-1.5 border-b border-gray-100">
                      <span class="font-semibold text-gray-700">全部成分</span>
                      <span class="text-gray-400 text-[11px]">{{ row.composition.total_files }} 文件 / {{ formatK(row.composition.total_lines) }} 行</span>
                    </div>
                    <div
                      v-for="item in allLanguages(row.composition)"
                      :key="item[0]"
                      class="flex items-center justify-between py-1"
                    >
                      <div class="flex items-center gap-1.5">
                        <span class="w-2 h-2 rounded-full" :style="{ background: langColor(item[0]) }"></span>
                        <span class="text-gray-700">{{ item[0] }}</span>
                      </div>
                      <div class="flex items-center gap-3 text-gray-400 text-[11px]">
                        <span>{{ item[1] }} 文件</span>
                        <span class="font-mono">{{ formatK(item[2]) }} 行</span>
                      </div>
                    </div>
                  </div>
                </el-popover>
              </div>
              <span v-else class="text-[12px] text-[#9ca3af] inline-flex items-center gap-1">
                <el-icon class="is-loading"><Loading /></el-icon>
                分析中...
              </span>
            </template>
          </el-table-column>

          <!-- Updated time -->
          <el-table-column label="更新时间" width="160" resizable>
            <template #default="{ row }">
              <span class="text-[12px] text-[#9ca3af]">{{ formatDate(row.updated_at) }}</span>
            </template>
          </el-table-column>

          <!-- Path (last before actions) -->
          <el-table-column prop="path" label="工程路径" min-width="280" resizable show-overflow-tooltip>
            <template #default="{ row }">
              <span class="font-mono text-[12px] text-[#6b7280]">{{ row.path }}</span>
            </template>
          </el-table-column>
          <!-- Workspace path -->
          <el-table-column label="空间站路径" min-width="200" resizable show-overflow-tooltip>
            <template #default="{ row }">
              <span v-if="row.workspace_path" class="font-mono text-[12px] text-[#2563eb]">{{ row.workspace_path }}</span>
              <span v-else class="text-[12px] text-[#d1d5db]">未绑定</span>
            </template>
          </el-table-column>

          <!-- Actions -->
          <el-table-column label="操作" width="190" fixed="right">
            <template #default="{ row }">
              <div class="flex items-center">
                <!-- Function tree dropdown -->
                <el-dropdown trigger="click" class="mx-1" @command="handleTreeCommand(row, $event)" @click.stop>
                  <el-button size="small" :icon="Share" circle title="功能清单树操作" class="!text-green-600 !border-green-300" @click.stop />
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item command="generate" :disabled="row.function_tree_status === 'generating'">
                        <el-icon><Document /></el-icon>
                        功能清单树生成
                      </el-dropdown-item>
                      <el-dropdown-item command="import">
                        <el-icon><Upload /></el-icon>
                        功能清单树导入
                      </el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
                <div class="mx-1">
                  <el-tooltip content="空间站详情" placement="top">
                    <el-button size="small" :icon="Monitor" circle @click="openStationDrawer(row)" class="!text-indigo-600 !border-indigo-300" />
                  </el-tooltip>
                </div>
                <div class="mx-1">
                  <el-tooltip content="更新成分" placement="top">
                    <el-button size="small" type="primary" :icon="DataLine" circle :loading="analyzingIds.has(row.id)" @click="reAnalyze(row)" />
                  </el-tooltip>
                </div>
                <div class="mx-1">
                  <el-tooltip content="编辑" placement="top">
                    <el-button size="small" :icon="Edit" circle @click="openEditDialog(row)" class="!border-[#e5e7eb]" />
                  </el-tooltip>
                </div>
                <div class="mx-1">
                  <el-tooltip content="删除" placement="top">
                    <el-button size="small" type="danger" :icon="Delete" circle @click="deleteProject(row)" />
                  </el-tooltip>
                </div>
              </div>
            </template>
          </el-table-column>

          <template #empty>
            <div class="py-16 text-center">
              <div class="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-[#f3f4f6] mb-3">
                <el-icon :size="28" class="text-[#9ca3af]"><FolderOpened /></el-icon>
              </div>
              <p class="text-[14px] text-[#6b7280] font-medium">暂无工程</p>
              <p class="text-[12px] text-[#9ca3af] mt-1">点击"添加工程"导入本地项目</p>
            </div>
          </template>
        </el-table>
      </div>
    </div>

    <!-- Create/Edit Drawer -->
    <el-drawer
      v-model="dialogVisible"
      :title="editMode ? '编辑工程' : '添加工程'"
      direction="rtl"
      size="640px"
    >
      <el-form label-width="100px" label-position="right">
        <el-form-item label="工程名称">
          <el-input v-model="form.name" placeholder="请输入工程名称" />
        </el-form-item>
        <el-form-item label="应用类型">
          <el-radio-group v-model="form.app_type">
            <el-radio-button label="HOS">HarmonyOS</el-radio-button>
            <el-radio-button label="AOS">Android</el-radio-button>
            <el-radio-button label="IOS">iOS</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="工程类别">
          <el-radio-group v-model="form.project_category">
            <el-radio-button label="source">源工程</el-radio-button>
            <el-radio-button label="transformed">转换工程</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="工程路径">
          <div class="flex w-full gap-2">
            <el-input v-model="form.path" placeholder="请输入或选择工程路径" class="flex-1" />
            <el-button :icon="FolderOpened" @click="selectFolder('path')">选择</el-button>
          </div>
        </el-form-item>
        <el-form-item label="空间站路径">
          <div class="flex w-full gap-2">
            <el-input v-model="form.workspace_path" placeholder="可选，绑定空间站工作目录" class="flex-1" />
            <el-button :icon="FolderOpened" @click="selectFolder('workspace_path')">选择</el-button>
          </div>
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="2"
            placeholder="可选描述"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveProject">确定</el-button>
      </template>
    </el-drawer>

    <!-- Folder Picker Dialog -->
    <el-dialog
      v-model="folderPickerVisible"
      title="选择工程目录"
      width="600px"
      class="!rounded-xl"
    >
      <div v-loading="browseLoading" class="folder-picker">
        <!-- Breadcrumb / current path -->
        <div class="flex items-center gap-2 mb-3 px-1">
          <el-button size="small" :icon="ArrowUp" @click="goUp" :disabled="!browseParent" text />
          <span class="font-mono text-[12px] text-gray-600 truncate flex-1">{{ browsePath || '我的电脑' }}</span>
        </div>
        <!-- Folder list -->
        <div class="border border-gray-100 rounded-lg overflow-hidden max-h-[400px] overflow-y-auto">
          <!-- Parent folder shortcut -->
          <div
            v-if="browseParent"
            class="flex items-center gap-2 px-3 py-2 hover:bg-blue-50 cursor-pointer transition-colors border-b border-gray-50"
            @click="goUp"
          >
            <el-icon class="text-gray-400"><FolderOpened /></el-icon>
            <span class="text-[13px] text-gray-400 italic">..</span>
          </div>
          <div
            v-for="item in browseItems"
            :key="item.path"
            class="flex items-center gap-2 px-3 py-2 cursor-pointer transition-colors border-b border-gray-50 last:border-0"
            :class="browsePath === item.path ? 'bg-blue-50' : 'hover:bg-gray-50'"
            @click="browseTo(item.path)"
          >
            <el-icon class="text-blue-400"><FolderOpened /></el-icon>
            <span class="text-[13px] text-gray-700 flex-1">{{ item.name }}</span>
            <span
              v-if="browsePath === item.path"
              class="text-[11px] text-blue-500 font-medium"
            >已选中</span>
          </div>
          <div v-if="browseItems.length === 0 && !browseLoading" class="py-8 text-center text-[12px] text-gray-400">
            无子目录
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="folderPickerVisible = false">取消</el-button>
        <el-button type="primary" :disabled="!browsePath" @click="selectAndClose(browsePath)">选择此目录</el-button>
      </template>
    </el-dialog>

    <!-- Function Tree Viewer Dialog -->
    <el-dialog
      v-model="treeViewerVisible"
      :title="`功能清单树 — ${treeViewerProject?.name || ''}`"
      width="900px"
      class="!rounded-xl"
    >
      <div v-loading="!treeViewerData" class="min-h-[300px]">
        <!-- View mode: Task output format (feature_tree.json with L1-L5 tree) -->
        <div v-if="!treeEditing && treeViewerData && isTaskTreeFormat" class="tree-view">
          <div class="flex items-center gap-3 mb-4 pb-3 border-b border-gray-100">
            <span class="text-[12px] text-gray-500">应用: <b class="text-gray-700">{{ treeViewerData?.app_name || 'N/A' }}</b></span>
            <span class="text-[12px] text-gray-500">L1: <b class="text-blue-700">{{ treeLevelCounts.L1 }}</b></span>
            <span class="text-[12px] text-gray-500">L2: <b class="text-gray-800">{{ treeLevelCounts.L2 }}</b></span>
            <span class="text-[12px] text-gray-500">L3: <b class="text-gray-700">{{ treeLevelCounts.L3 }}</b></span>
            <span class="text-[12px] text-gray-500">L4: <b class="text-gray-600">{{ treeLevelCounts.L4 }}</b></span>
            <span class="text-[12px] text-gray-500">L5: <b class="text-gray-500">{{ treeLevelCounts.L5 }}</b></span>
            <span class="text-[12px] text-gray-400">合计: <b class="text-gray-600">{{ treeLevelCounts.L1 + treeLevelCounts.L2 + treeLevelCounts.L3 + treeLevelCounts.L4 + treeLevelCounts.L5 }}</b></span>
          </div>
          <div class="max-h-[500px] overflow-y-auto pr-1">
            <!-- L1 -->
            <div v-for="(l1, i1) in treeViewerData.tree" :key="'l1-'+i1" class="mb-1">
              <div
                class="flex items-center gap-1.5 py-1 cursor-pointer hover:bg-blue-50 rounded transition-colors"
                @click="toggleTreeNode(treeNodeKey(l1, ''))"
              >
                <el-icon :size="12" class="text-gray-400 transition-transform" :class="isTreeNodeExpanded(treeNodeKey(l1, '')) ? 'rotate-90' : ''"><CaretRight /></el-icon>
                <span class="font-semibold text-[13px] text-blue-700">{{ l1.name }}</span>
                <span class="text-[10px] px-1.5 py-0.5 rounded bg-blue-100 text-blue-600">{{ l1.level }}</span>
                <span class="text-[10px] text-gray-400">{{ l1.children?.length || 0 }} 子节点</span>
              </div>
              <!-- L2 -->
              <div v-if="isTreeNodeExpanded(treeNodeKey(l1, ''))" class="ml-4 pl-2 border-l border-blue-200">
                <div v-for="(l2, i2) in l1.children || []" :key="'l2-'+i1+'-'+i2" class="mb-0.5">
                  <div
                    class="flex items-center gap-1.5 py-0.5 cursor-pointer hover:bg-gray-50 rounded transition-colors"
                    @click="toggleTreeNode(treeNodeKey(l2, treeNodeKey(l1, '')))"
                  >
                    <el-icon :size="11" class="text-gray-400 transition-transform" :class="isTreeNodeExpanded(treeNodeKey(l2, treeNodeKey(l1, ''))) ? 'rotate-90' : ''"><CaretRight /></el-icon>
                    <span class="font-medium text-[12px] text-gray-800">{{ l2.name }}</span>
                    <span class="text-[9px] px-1 py-0.5 rounded bg-gray-100 text-gray-500">{{ l2.level }}</span>
                  </div>
                  <!-- L3 -->
                  <div v-if="isTreeNodeExpanded(treeNodeKey(l2, treeNodeKey(l1, '')))" class="ml-4 pl-2 border-l border-gray-200">
                    <div v-for="(l3, i3) in l2.children || []" :key="'l3-'+i1+'-'+i2+'-'+i3" class="mb-0.5">
                      <div
                        class="flex items-center gap-1.5 py-0.5 cursor-pointer hover:bg-gray-50 rounded transition-colors"
                        @click="toggleTreeNode(treeNodeKey(l3, treeNodeKey(l2, treeNodeKey(l1, ''))))"
                      >
                        <el-icon :size="10" class="text-gray-400 transition-transform" :class="isTreeNodeExpanded(treeNodeKey(l3, treeNodeKey(l2, treeNodeKey(l1, '')))) ? 'rotate-90' : ''"><CaretRight /></el-icon>
                        <span class="text-[12px] text-gray-700">{{ l3.name }}</span>
                        <span class="text-[9px] px-1 py-0.5 rounded bg-gray-50 text-gray-400">{{ l3.level }}</span>
                      </div>
                      <!-- L4 -->
                      <div v-if="isTreeNodeExpanded(treeNodeKey(l3, treeNodeKey(l2, treeNodeKey(l1, ''))))" class="ml-4 pl-2 border-l border-gray-200">
                        <div v-for="(l4, i4) in l3.children || []" :key="'l4-'+i1+'-'+i2+'-'+i3+'-'+i4" class="mb-0.5">
                          <div
                            class="flex items-center gap-1.5 py-0.5 cursor-pointer hover:bg-gray-50 rounded transition-colors"
                            @click="toggleTreeNode(treeNodeKey(l4, treeNodeKey(l3, treeNodeKey(l2, treeNodeKey(l1, '')))))"
                          >
                            <el-icon :size="10" class="text-gray-400 transition-transform" :class="isTreeNodeExpanded(treeNodeKey(l4, treeNodeKey(l3, treeNodeKey(l2, treeNodeKey(l1, ''))))) ? 'rotate-90' : ''"><CaretRight /></el-icon>
                            <span class="text-[12px] text-gray-600">{{ l4.name }}</span>
                            <span class="text-[9px] px-1 py-0.5 rounded bg-gray-50 text-gray-400">{{ l4.level }}</span>
                          </div>
                          <!-- L5 (leaf) -->
                          <div v-if="isTreeNodeExpanded(treeNodeKey(l4, treeNodeKey(l3, treeNodeKey(l2, treeNodeKey(l1, '')))))" class="ml-4 pl-2 border-l border-gray-200">
                            <div v-for="(l5, i5) in l4.children || []" :key="'l5-'+i1+'-'+i2+'-'+i3+'-'+i4+'-'+i5" class="py-0.5">
                              <div class="flex items-center gap-1.5 py-0.5">
                                <span class="w-1.5 h-1.5 rounded-full bg-gray-300 inline-block"></span>
                                <span class="text-[11px] text-gray-500">{{ l5.name }}</span>
                                <span class="text-[9px] text-gray-400">{{ l5.level }}</span>
                              </div>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
        <!-- View mode: Legacy format (_generate_function_tree with modules/summary) -->
        <div v-else-if="!treeEditing && treeViewerData" class="tree-view">
          <div class="flex items-center gap-3 mb-4 pb-3 border-b border-gray-100">
            <span class="text-[12px] text-gray-500">模块: <b class="text-gray-700">{{ treeViewerData?.summary?.total_modules || 0 }}</b></span>
            <span class="text-[12px] text-gray-500">页面: <b class="text-gray-700">{{ treeViewerData?.summary?.total_pages || 0 }}</b></span>
            <span class="text-[12px] text-gray-500">组件: <b class="text-gray-700">{{ treeViewerData?.summary?.total_components || 0 }}</b></span>
            <span class="text-[12px] text-gray-500">服务: <b class="text-gray-700">{{ treeViewerData?.summary?.total_services || 0 }}</b></span>
          </div>
          <div class="max-h-[400px] overflow-y-auto">
            <div v-for="mod in treeViewerData?.modules || []" :key="mod.name" class="mb-3">
              <div class="flex items-center gap-2 mb-1">
                <el-icon class="text-blue-500" :size="14"><FolderOpened /></el-icon>
                <span class="font-semibold text-[13px] text-gray-800">{{ mod.name }}</span>
                <span class="text-[10px] px-1.5 py-0.5 rounded bg-gray-100 text-gray-500">{{ mod.type }}</span>
              </div>
              <div class="ml-5 pl-3 border-l border-gray-200">
                <div v-if="mod.pages?.length" class="mb-1">
                  <span class="text-[11px] text-gray-400 mr-2">Pages:</span>
                  <span v-for="p in mod.pages" :key="p.path" class="text-[11px] text-gray-600 mr-2">{{ p.name }}</span>
                </div>
                <div v-if="mod.components?.length" class="mb-1">
                  <span class="text-[11px] text-gray-400 mr-2">Components:</span>
                  <span v-for="c in mod.components" :key="c.path" class="text-[11px] text-gray-600 mr-2">{{ c.name }}</span>
                </div>
                <div v-if="mod.services?.length" class="mb-1">
                  <span class="text-[11px] text-gray-400 mr-2">Services:</span>
                  <span v-for="s in mod.services" :key="s.path" class="text-[11px] text-gray-600 mr-2">{{ s.name }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
        <!-- Edit mode -->
        <div v-if="treeEditing" class="tree-edit">
          <el-input
            v-model="treeEditJson"
            type="textarea"
            :rows="18"
            class="font-mono"
            placeholder="编辑 JSON..."
          />
        </div>
      </div>
      <template #footer>
        <template v-if="treeEditing">
          <el-button @click="cancelTreeEdit">取消</el-button>
          <el-button type="primary" @click="saveTreeEdit">保存</el-button>
        </template>
        <template v-else>
          <el-button @click="treeViewerVisible = false">关闭</el-button>
          <el-button type="warning" :icon="Edit" @click="startTreeEdit">修改</el-button>
        </template>
      </template>
    </el-dialog>

    <!-- Import Tree Dialog -->
    <el-dialog
      v-model="importDialogVisible"
      title="功能清单树导入"
      width="600px"
      class="!rounded-xl"
    >
      <el-input
        v-model="importJson"
        type="textarea"
        :rows="12"
        class="font-mono"
        placeholder='粘贴功能清单树 JSON 数据...'
      />
      <template #footer>
        <el-button @click="importDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="doImport">导入</el-button>
      </template>
    </el-dialog>

    <!-- Workspace Station Detail Drawer -->
    <el-drawer
      v-model="stationDrawerVisible"
      direction="rtl"
      :size="stationFullscreen ? '100%' : '800px'"
      class="station-detail-drawer"
    >
      <template #header>
        <div class="flex items-center justify-between w-full pr-2">
          <span class="text-[16px] font-medium text-[var(--text-primary)] truncate">空间站详情 — {{ stationProject?.name || '' }}</span>
          <el-button text size="small" @click="stationFullscreen = !stationFullscreen" class="!p-1 !h-7">
            <svg v-if="!stationFullscreen" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M9.2 2.8h4v4" /><path d="M13 3 9 7" /><path d="M6.8 13.2h-4v-4" /><path d="M3 13 7 9" />
            </svg>
            <svg v-else viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M9.2 2.8h4v4" /><path d="M13 3 9 7" /><path d="M6.8 13.2h-4v-4" /><path d="M3 13 7 9" />
            </svg>
          </el-button>
        </div>
      </template>

      <div v-if="stationProject" v-loading="stationLoading" class="px-1">
        <!-- No workspace path -->
        <div v-if="!stationProject.workspace_path" class="py-16 text-center">
          <div class="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-[var(--bg-hover)] mb-3">
            <el-icon :size="26" class="text-[var(--text-muted)]"><Monitor /></el-icon>
          </div>
          <p class="text-[14px] text-[var(--text-muted)] font-medium">该工程未绑定空间站路径</p>
          <p class="text-[12px] text-[var(--text-muted)] mt-1 opacity-60">请在编辑工程时设置"空间站路径"</p>
        </div>

        <template v-else-if="stationProjectWs">
          <!-- Project info card -->
          <div class="mb-4 p-4 rounded-[var(--radius-lg)] bg-[var(--bg-card)] border border-[var(--border-card)]">
            <div class="flex items-center gap-2 mb-3">
              <div class="flex items-center justify-center w-9 h-9 rounded-[var(--radius-md)] bg-[var(--bg-active)]">
                <el-icon :size="18" class="text-[var(--accent-blue)]"><FolderOpened /></el-icon>
              </div>
              <div>
                <div class="text-[15px] font-semibold text-[var(--text-primary)]">{{ stationProjectWs.name }}</div>
                <div class="text-[11px] text-[var(--text-muted)]">项目空间站</div>
              </div>
              <div class="ml-auto flex items-center gap-1.5">
                <span class="text-[10px] px-2 py-0.5 rounded-[4px] font-medium" :style="{ background: appTypeInfo(stationProject.app_type).bg, color: appTypeInfo(stationProject.app_type).color }">
                  {{ appTypeInfo(stationProject.app_type).label }}
                </span>
              </div>
            </div>
            <div class="flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
              <el-icon :size="11"><FolderOpened /></el-icon>
              <span class="font-mono break-all">{{ stationProject.workspace_path }}</span>
            </div>
          </div>

          <!-- Section title -->
          <div class="flex items-center gap-2 mb-3">
            <span class="text-[13px] font-semibold text-[var(--text-primary)]">场景空间站</span>
          </div>

          <!-- Scenario cards -->
          <div v-if="stationProjectWs.scenario_workspaces?.length" class="space-y-3">
            <div
              v-for="sw in stationProjectWs.scenario_workspaces"
              :key="sw.id"
              class="rounded-[var(--radius-lg)] border border-[var(--border-card)] bg-[var(--bg-card)] overflow-hidden"
            >
              <!-- Scenario header (clickable to expand/collapse) -->
              <div
                class="flex items-center gap-2 px-4 py-3 cursor-pointer hover:bg-[var(--bg-hover)] transition-colors"
                @click="toggleScenario(sw.id)"
              >
                <el-icon :size="12" class="text-[var(--text-muted)] transition-transform duration-200" :class="stationExpandedScenarios.has(sw.id) ? 'rotate-90' : ''"><CaretRight /></el-icon>
                <el-icon :size="16" class="text-[var(--accent-blue)]"><FolderOpened /></el-icon>
                <span class="text-[13px] font-medium text-[var(--text-primary)]">{{ sw.scenario_name || sw.scenario_id }}</span>
              </div>

              <!-- Scenario body (expanded) -->
              <div v-if="stationExpandedScenarios.has(sw.id)" class="px-4 pb-4 border-t border-[var(--border-subtle)]">
                <!-- Coding Agents -->
                <div class="mt-3 mb-3">
                  <div class="text-[11px] text-[var(--text-muted)] mb-2">Coding Agent</div>
                  <div v-if="sw.agents?.length" class="space-y-2">
                    <div
                      v-for="agent in sw.agents"
                      :key="agent.name"
                      class="rounded-[var(--radius-md)] border border-[var(--border-subtle)] overflow-hidden"
                    >
                      <!-- Agent header -->
                      <div class="flex items-center gap-2 px-3 py-2 bg-[var(--bg-hover)]">
                        <span class="text-[12px] font-semibold text-[var(--text-primary)]">{{ agent.label }}</span>
                        <span class="text-[10px] text-[var(--text-muted)] font-mono">{{ agent.dir }}</span>
                        <span class="ml-auto flex items-center gap-2">
                          <span v-if="agent.skills?.length" class="text-[10px] text-[var(--text-muted)]">{{ agent.skills.length }} skills</span>
                          <el-button text size="small" class="!text-[var(--accent-blue)] !p-1 !h-6 !text-[10px]" @click.stop="viewAgentConfig(agent, sw.scenario_id)">查看配置</el-button>
                        </span>
                      </div>
                      <!-- Skills list -->
                      <div v-if="agent.skills?.length" class="px-3 py-2 flex flex-wrap gap-1.5">
                        <span
                          v-for="skill in agent.skills"
                          :key="skill.name"
                          class="inline-flex items-center gap-1 px-2 py-0.5 rounded-[4px] bg-[var(--bg-active)] text-[var(--accent-blue)] text-[10px] font-medium"
                          :title="skill.description"
                        >
                          {{ skill.name }}
                        </span>
                      </div>
                      <div v-else class="px-3 py-2 text-[10px] text-[var(--text-muted)] opacity-60">无 Skill</div>
                    </div>
                  </div>
                  <div v-else class="text-[11px] text-[var(--text-muted)] opacity-60 py-2">暂无 Agent 配置</div>
                </div>
              </div>
            </div>
          </div>

          <!-- No scenarios -->
          <div v-else class="py-8 text-center">
            <div class="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-[var(--bg-hover)] mb-2">
              <el-icon :size="22" class="text-[var(--text-muted)] opacity-50"><FolderOpened /></el-icon>
            </div>
            <p class="text-[12px] text-[var(--text-muted)]">暂无场景空间站</p>
          </div>
        </template>

        <!-- Not found in workspace data -->
        <div v-else-if="!stationLoading" class="py-16 text-center">
          <div class="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-[var(--bg-hover)] mb-3">
            <el-icon :size="26" class="text-[var(--text-muted)]"><Monitor /></el-icon>
          </div>
          <p class="text-[14px] text-[var(--text-muted)] font-medium">未找到对应的空间站数据</p>
          <p class="text-[11px] text-[var(--text-muted)] mt-1 opacity-60">请确认空间站路径已正确绑定</p>
        </div>
      </div>

      <template #footer>
        <el-button @click="stationDrawerVisible = false">关闭</el-button>
      </template>
    </el-drawer>

    <!-- Agent Config Viewer Dialog -->
    <el-dialog
      v-model="configViewerVisible"
      :title="configViewerTitle"
      width="600px"
      class="!rounded-xl"
      append-to-body
    >
      <pre class="bg-[#1a1a2e] text-[#e0e0e0] rounded-lg p-4 overflow-auto max-h-[500px] text-[12px] leading-relaxed font-mono">{{ configViewerContent }}</pre>
    </el-dialog>
  </div>
</template>

<style scoped>
:deep(.el-table) {
  --el-table-border-color: #eef0f3;
  --el-table-header-bg-color: #fafbfc;
}

/* Make column resize handles visible and easy to grab */
:deep(.el-table th.el-table__column .el-table__column-resize-handler) {
  width: 8px;
  right: -4px;
}

:deep(.el-table th.el-table__column:hover .el-table__column-resize-handler) {
  border-right: 2px solid #409eff;
}

:deep(.el-table th) {
  border-bottom: 2px solid #eef0f3 !important;
}

:deep(.el-table td) {
  border-bottom: 1px solid #f3f4f6 !important;
}

:deep(.project-row:hover > td) {
  background: #f8f9fb !important;
}

:deep(.el-table__column-resize-handler) {
  width: 8px;
}

:deep(.el-dialog) {
  border-radius: 14px;
}

:deep(.el-dialog__header) {
  border-bottom: 1px solid #f3f4f6;
  padding-bottom: 16px;
}

:deep(.el-dialog__body) {
  padding-top: 20px;
}

:deep(.station-detail-drawer .el-drawer__body) {
  padding: 16px 20px;
}

:deep(.station-detail-drawer .el-drawer__footer) {
  border-top: 1px solid #f3f4f6;
  padding: 12px 20px;
}
</style>
