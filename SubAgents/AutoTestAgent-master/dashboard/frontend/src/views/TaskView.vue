<template>
  <div class="task-page">
    <transition name="float-bar">
      <div v-if="showBatchBar" class="float-bar">
        <div class="float-bar-inner">
          <span class="float-bar-count">已选 <strong>{{ selectedIds.length }}</strong> 个</span>
          <UiButton size="small" @click="selectAllTasks">全选</UiButton>
          <UiButton type="danger" size="small" :disabled="selectedIds.length === 0" :loading="batchDeleting" @click="handleBatchDelete">删除</UiButton>
          <UiButton size="small" @click="exitBatchMode">取消</UiButton>
        </div>
      </div>
    </transition>

    <div class="page-header">
      <div class="header-left">
        <h1 class="page-title">任务管理</h1>
        <span class="task-count">{{ totalFiltered }} tasks</span>
        <span v-if="isPolling" class="live-indicator">
          <span class="live-dot"></span>
          LIVE
        </span>
      </div>
      <div class="header-right">
        <UiButton @click="batchMode ? exitBatchMode() : (batchMode = true)">
          {{ batchMode ? '取消选择' : '批量选择' }}
        </UiButton>
        <UiButton class="refresh-btn" :loading="taskStore.loading" @click="refreshTasks" title="刷新">
          <svg width="15" height="15" viewBox="0 0 15 15" fill="none"><path d="M1.5 7.5a6 6 0 0 1 10.2-4.3M13.5 7.5a6 6 0 0 1-10.2 4.3" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/><path d="M11.7 1v2.2H9.5M3.3 14v-2.2h2.2" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </UiButton>
        <UiButton class="comparison-btn" @click="comparisonDialogVisible = true">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style="margin-right:4px"><path d="M2 4h4v6H2V4zm6-2h4v10H8V2z" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
          新建对比
        </UiButton>
        <UiButton type="primary" class="create-btn" @click="dialogVisible = true">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style="margin-right:4px"><path d="M7 1v12M1 7h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          新建任务
        </UiButton>
      </div>
    </div>

    <div class="search-bar">
      <div class="search-wrap">
        <svg class="search-icon" width="15" height="15" viewBox="0 0 15 15" fill="none"><circle cx="6.5" cy="6.5" r="5" stroke="currentColor" stroke-width="1.4"/><path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>
        <input v-model="searchQuery" type="text" placeholder="搜索任务名称、ID 或描述..." class="search-field" />
        <button v-if="searchQuery" class="search-clear" @click="searchQuery = ''" title="清除搜索">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 2l8 8M10 2l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
        </button>
      </div>
    </div>

    <div class="type-filter-row">
      <button :class="['type-chip', { active: typeFilter === '' }]" @click="typeFilter = ''">全部</button>
      <button :class="['type-chip', { active: typeFilter === 'single-case' }]" @click="typeFilter = typeFilter === 'single-case' ? '' : 'single-case'">
        <span class="chip-dot chip-dot-single"></span>单用例        <span class="chip-count">{{ typeCounts.singleCase }}</span>
      </button>
      <button :class="['type-chip', { active: typeFilter === 'multi-case' }]" @click="typeFilter = typeFilter === 'multi-case' ? '' : 'multi-case'">
        <span class="chip-dot chip-dot-multi"></span>多用例<span class="chip-count">{{ typeCounts.multiCase }}</span>
      </button>
      <button :class="['type-chip', { active: typeFilter === 'single-plan' }]" @click="typeFilter = typeFilter === 'single-plan' ? '' : 'single-plan'">
        <span class="chip-dot chip-dot-splan"></span>单计划<span class="chip-count">{{ typeCounts.singlePlan }}</span>
      </button>
      <button :class="['type-chip', { active: typeFilter === 'multi-plan' }]" @click="typeFilter = typeFilter === 'multi-plan' ? '' : 'multi-plan'">
        <span class="chip-dot chip-dot-mplan"></span>多计划<span class="chip-count">{{ typeCounts.multiPlan }}</span>
      </button>
      <button :class="['type-chip', { active: typeFilter === 'comparison' }]" @click="typeFilter = typeFilter === 'comparison' ? '' : 'comparison'">
        <span class="chip-dot chip-dot-comparison"></span>对比组<span class="chip-count">{{ typeCounts.comparison }}</span>
      </button>
    </div>

    <div class="stats-row">
      <div class="stat-card" :class="{ active: statusFilter === '' }" @click="statusFilter = ''">
        <div class="stat-icon icon-all">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><rect x="2" y="2" width="14" height="14" rx="3" stroke="currentColor" stroke-width="1.5"/><path d="M6 7h6M6 11h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ statsCounts.total }}</span>
          <span class="stat-label">全部任务</span>
        </div>
      </div>
      <div class="stat-card" :class="{ active: statusFilter === 'running' }" @click="statusFilter = statusFilter === 'running' ? '' : 'running'">
        <div class="stat-icon icon-running">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="7" stroke="currentColor" stroke-width="1.5"/><path d="M7 6l5 3-5 3V6z" fill="currentColor"/></svg>
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ statsCounts.running }}</span>
          <span class="stat-label">正在执行</span>
        </div>
      </div>
      <div class="stat-card" :class="{ active: statusFilter === 'pending' }" @click="statusFilter = statusFilter === 'pending' ? '' : 'pending'">
        <div class="stat-icon icon-pending">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="7" stroke="currentColor" stroke-width="1.5"/><path d="M9 5v4l3 2" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ statsCounts.pending }}</span>
          <span class="stat-label">等待执行</span>
        </div>
      </div>
      <div class="stat-card" :class="{ active: statusFilter === 'completed' }" @click="statusFilter = statusFilter === 'completed' ? '' : 'completed'">
        <div class="stat-icon icon-done">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="7" stroke="currentColor" stroke-width="1.5"/><path d="M6 9l2 2 4-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ statsCounts.completed }}</span>
          <span class="stat-label">执行完成</span>
        </div>
      </div>
      <div class="stat-card" :class="{ active: statusFilter === 'failed' }" @click="statusFilter = statusFilter === 'failed' ? '' : 'failed'">
        <div class="stat-icon icon-failed">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="7" stroke="currentColor" stroke-width="1.5"/><path d="M6.5 6.5l5 5M11.5 6.5l-5 5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ statsCounts.failed }}</span>
          <span class="stat-label">执行失败</span>
        </div>
      </div>
    </div>

    <div class="table-area">
      <div v-if="displayedTasks.length > 0" class="ui-table-wrap">
        <table class="ui-table task-table" :class="{ 'batch-mode': batchMode }">
          <thead>
            <tr>
              <th class="selection-col"></th>
              <th>状态</th>
              <th>名称</th>
              <th>通过率</th>
              <th>准确率</th>
              <th>创建时间</th>
              <th class="action-col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, idx) in displayedTasks" :key="row.task_id"
              :class="['row-' + row.status, idx % 2 === 1 ? 'stripe' : '']"
              @click="onRowClick(row)">
              <td class="selection-col" @click.stop>
                <UiCheckbox :model-value="selectedIds.includes(row.task_id)" @click.stop @change="toggleSelection(row.task_id)" />
              </td>
              <td>
                <span :class="['status-badge', `badge-${row.status}`]">
                  <span :class="['badge-dot', `dot-${row.status}`]"></span>
                  {{ statusText(row.status) }}
                </span>
              </td>
              <td>
                <div class="name-cell">
                  <span v-if="row.comparison_group_id" class="source-badge source-comparison" @click.stop="navigateToComparison(row.comparison_group_id)">对比组</span>
                  <span v-else-if="(row.source_plans?.length ?? 0) > 1" class="source-badge source-mplan">多计划</span>
                  <span v-else-if="row.source_plans?.length === 1" class="source-badge source-splan">单计划</span>
                  <!-- 判断标准：cases.length > 1 为多用例，<= 1 为单用例（与后端 routes/tasks.py 对齐） -->
                  <span v-else-if="(row.cases?.length ?? 0) > 1" class="source-badge source-multi">多用例</span>
                  <span v-else class="source-badge source-single">单用例</span>
                  <span class="task-name" :title="row.task_name || row.task_id">{{ row.task_name || row.task_id }}</span>
                </div>
              </td>
              <td>
                <span v-if="row.total_cases != null && row.total_cases > 0" class="rate-cell">
                  <span :class="['rate-bar', passRateClass(row)]" :style="{ width: passRatePercent(row) + '%' }"></span>
                  <span class="rate-text">{{ row.pass_count ?? 0 }}/{{ row.total_cases }}</span>
                  <span class="rate-pct">{{ passRatePercent(row) }}%</span>
                </span>
                <span v-else class="rate-na">-</span>
              </td>
              <td>
                <span v-if="row.accuracy != null" :class="['accuracy-cell', accuracyClass(row.accuracy)]">
                  {{ row.accuracy }}%
                </span>
                <span v-else class="rate-na">-</span>
              </td>
              <td>
                <span class="task-time">{{ formatTime(row.created_at) }}</span>
              </td>
              <td class="action-col" @click.stop>
                <button v-if="row.status === 'running' || row.status === 'pending'" class="row-action-btn action-stop" @click="handleCancel(row)">取消</button>
                <button v-else class="row-action-btn" @click="handleRerun(row)">重新执行</button>
                <button class="row-action-btn action-danger" @click="handleSingleDelete(row)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <UiPagination v-if="displayedTasks.length > 0" :total="totalFiltered" :page-size="pageSize" v-model:current-page="currentPage" />

      <div v-else class="empty-state">
        <div class="empty-icon">
          <svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="3" y="5" width="22" height="18" rx="3" stroke="currentColor" stroke-width="1.5"/><path d="M3 10h22" stroke="currentColor" stroke-width="1.5"/><circle cx="7" cy="7.5" r="1" fill="currentColor"/><circle cx="10" cy="7.5" r="1" fill="currentColor"/><circle cx="13" cy="7.5" r="1" fill="currentColor"/><path d="M9 16h10M9 19h6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
        </div>
        <p class="empty-title">{{ statusFilter || typeFilter || searchQuery ? '该筛选下暂无任务' : '暂无测试任务' }}</p>
        <p class="empty-desc">{{ statusFilter ? '点击其他状态卡片切换筛选' : '点击「新建任务」开始自动化测试' }}</p>
        <UiButton v-if="!statusFilter" type="primary" @click="dialogVisible = true" class="empty-create-btn">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style="margin-right:4px"><path d="M7 1v12M1 7h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          新建任务
        </UiButton>
      </div>
    </div>

    <UiModal v-model="dialogVisible" :width="520" class="create-dialog" @close="form = { task: '', task_name: '' }">
      <template #header>
        <div class="dialog-header">
          <div class="dialog-icon">
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none"><path d="M10 2v16M2 10h16" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          </div>
          <div>
            <h3>新建测试任务</h3>
            <p class="dialog-sub">通过自然语言描述指定设备测试操作</p>
          </div>
        </div>
      </template>
      <form @submit.prevent="submitTask" class="dialog-form">
        <div class="ui-form-item">
          <label class="ui-form-label">任务描述</label>
          <UiInput v-model="form.task" type="textarea" :rows="4" placeholder="例如：打开设置应用，将屏幕亮度调至50%" class="task-input" />
        </div>
        <div class="ui-form-item">
          <label class="ui-form-label">用例名称</label>
          <UiInput v-model="form.task_name" placeholder="可选，为本次测试命名" />
        </div>
      </form>
      <template #footer>
        <UiButton @click="dialogVisible = false">取消</UiButton>
        <UiButton type="primary" :loading="submitting" :disabled="!form.task" @click="submitTask" class="submit-btn">
          {{ submitting ? '提交中...' : '提交任务' }}
        </UiButton>
      </template>
    </UiModal>

    <ComparisonCreateDialog v-model="comparisonDialogVisible" @created="onComparisonCreated" />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useTaskStore } from '@/composables/useTaskStore'
import { createTask, listTasks } from '@/api'
import type { TaskRequest, TaskStatus } from '@/types'
import { UiButton, UiInput, UiCheckbox, UiModal, UiPagination, Toast, confirm } from '@/ui'
import ComparisonCreateDialog from '@/components/ComparisonCreateDialog.vue'

const router = useRouter()
const taskStore = useTaskStore()
const submitting = ref(false)
const dialogVisible = ref(false)
const comparisonDialogVisible = ref(false)
const selectedIds = ref<string[]>([])
const batchDeleting = ref(false)
const batchMode = ref(false)
const statusFilter = ref('')
const typeFilter = ref('')
const searchQuery = ref('')
const currentPage = ref(1)
const pageSize = 20
let pollTimer: ReturnType<typeof setInterval> | null = null

// 全量任务列表（仅用于统计卡片计数）
const allTasks = ref<TaskStatus[]>([])

const showBatchBar = computed(() => batchMode.value || selectedIds.value.length > 0)
const isPolling = computed(() => !!pollTimer)

// 基于全量数据计算统计（用于筛选卡片）
const statsCounts = computed(() => {
  let base = allTasks.value
  if (typeFilter.value === 'single-case') {
    // 判断标准：cases.length <= 1 为单用例（与后端 routes/tasks.py 对齐，后端为单用例合成 cases=[{...}]）
    base = base.filter(t => (t.cases?.length ?? 0) <= 1 && !t.source_plans?.length && !t.comparison_group_id)
  } else if (typeFilter.value === 'multi-case') {
    base = base.filter(t => (t.cases?.length ?? 0) > 1 && !t.source_plans?.length)
  } else if (typeFilter.value === 'single-plan') {
    base = base.filter(t => t.source_plans?.length === 1)
  } else if (typeFilter.value === 'multi-plan') {
    base = base.filter(t => (t.source_plans?.length ?? 0) > 1)
  } else if (typeFilter.value === 'comparison') {
    base = base.filter(t => !!t.comparison_group_id)
  }
  return {
    total: base.length,
    running: base.filter(t => t.status === 'running').length,
    pending: base.filter(t => t.status === 'pending').length,
    completed: base.filter(t => t.status === 'completed').length,
    failed: base.filter(t => t.status === 'cancelled' || t.status === 'failed' || t.status === 'interrupted').length,
  }
})

// 基于全量数据计算类型筛选计数
const typeCounts = computed(() => ({
  singleCase: allTasks.value.filter(t => (t.cases?.length ?? 0) <= 1 && !t.source_plans?.length && !t.comparison_group_id).length,
  multiCase: allTasks.value.filter(t => (t.cases?.length ?? 0) > 1 && !t.source_plans?.length).length,
  singlePlan: allTasks.value.filter(t => t.source_plans?.length === 1).length,
  multiPlan: allTasks.value.filter(t => (t.source_plans?.length ?? 0) > 1).length,
  comparison: allTasks.value.filter(t => !!t.comparison_group_id).length,
}))

const hasRunning = computed(() => allTasks.value.some(t => t.status === 'running' || t.status === 'pending'))

// 服务端分页数据直接使用 store
const displayedTasks = computed(() => taskStore.tasks)
const totalFiltered = computed(() => taskStore.total)

const form = ref<TaskRequest>({ task: '', task_name: '' })

function statusText(status: string): string {
  const map: Record<string, string> = {
    pending: '等待执行',
    running: '正在执行',
    completed: '执行完成',
    cancelled: '用户取消',
    failed: '执行失败',
    interrupted: '已中断'
  }
  return map[status] || status
}

function formatTime(iso: string): string {
  try { return new Date(iso).toLocaleString('zh-CN') } catch { return iso }
}

function passRatePercent(row: TaskStatus): number {
  if (!row.total_cases || row.total_cases === 0) return 0
  return Math.round(((row.pass_count ?? 0) / row.total_cases) * 100)
}

function passRateClass(row: TaskStatus): string {
  const pct = passRatePercent(row)
  if (pct >= 80) return 'rate-high'
  if (pct >= 50) return 'rate-mid'
  return 'rate-low'
}

function accuracyClass(accuracy: number): string {
  if (accuracy >= 80) return 'acc-high'
  if (accuracy >= 50) return 'acc-mid'
  return 'acc-low'
}

function toggleSelection(taskId: string) {
  const idx = selectedIds.value.indexOf(taskId)
  if (idx === -1) {
    selectedIds.value.push(taskId)
  } else {
    selectedIds.value.splice(idx, 1)
  }
}

function selectAllTasks() {
  selectedIds.value = displayedTasks.value.map(r => r.task_id)
}

function exitBatchMode() {
  batchMode.value = false
  selectedIds.value = []
}

async function handleBatchDelete() {
  if (selectedIds.value.length === 0) return
  try {
    await confirm(`确认删除 ${selectedIds.value.length} 个任务？`, '批量删除')
  } catch { return }
  batchDeleting.value = true
  try {
    await refreshTasks()
    const validIds = selectedIds.value.filter(id => taskStore.tasks.some(t => t.task_id === id))
    if (validIds.length === 0) {
      Toast.warning('所选任务已不存在，请刷新页面')
      selectedIds.value = []
      exitBatchMode()
      return
    }
    const deleted = await taskStore.batchDeleteTasks(validIds)
    selectedIds.value = []
    if (deleted.length === validIds.length) {
      Toast.success(`已删除 ${deleted.length} 个任务`)
    } else {
      Toast.warning(`已删除 ${deleted.length} 个任务，${validIds.length - deleted.length} 个任务不存在`)
    }
    exitBatchMode()
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '批量删除失败')
  } finally { batchDeleting.value = false }
}

function onRowClick(row: TaskStatus) {
  router.push({ name: 'task-detail', params: { id: row.task_id } })
}

function navigateToComparison(groupId: string) {
  router.push({ name: 'comparison-report', params: { groupId } })
}

function onComparisonCreated() {
  refreshTasks()
}

async function handleRerun(row: TaskStatus) {
  try {
    const cases = row.cases ?? []
    if (cases.length > 1) {
      const result = await taskStore.createTask({
        task: row.task,
        task_name: row.task_name || '',
        cases,
        source_plans: row.source_plans || [],
        source_cases: row.source_cases || [],
      })
      startPolling()
      Toast.success('批量任务已重新提交')
      router.push({ name: 'task-detail', params: { id: result.task_id } })
    } else {
      const result = await taskStore.createTask({ task: row.task, task_name: row.task_name || '' })
      startPolling()
      Toast.success('任务已重新提交')
      router.push({ name: 'task-detail', params: { id: result.task_id } })
    }
  } catch (err) {
    console.error('重新执行失败:', err)
    Toast.error('重新执行失败')
  }
}

async function handleCancel(row: TaskStatus) {
  try {
    await confirm(`确认取消任务「${row.task_name || row.task_id}」？`, '取消任务')
    await taskStore.cancelTask(row.task_id)
    Toast.success('任务已取消')
    await refreshTasks()
  } catch { }
}

async function handleSingleDelete(row: TaskStatus) {
  try {
    await confirm(`确认删除任务「${row.task_name || row.task_id}」？`, '删除任务')
    await taskStore.deleteTask(row.task_id)
    Toast.success('已删除')
  } catch { }
}

async function submitTask() {
  if (!form.value.task || submitting.value) return
  submitting.value = true
  try {
    const result = await taskStore.createTask(form.value)
    form.value = { task: '', task_name: '' }
    dialogVisible.value = false
    startPolling()
  } catch (err) { console.error('提交失败:', err); Toast.error('提交任务失败') }
  finally { submitting.value = false }
}

// 服务端分页 + 过滤获取
async function fetchPaginated() {
  taskStore.setFilters({
    status: statusFilter.value,
    search: searchQuery.value,
    taskType: typeFilter.value,
  })
  taskStore.currentPage = currentPage.value
  taskStore.pageSize = pageSize
  await taskStore.fetchTasksPaginated()
}

// 获取全量数据用于统计卡片
async function fetchStats() {
  try {
    allTasks.value = await listTasks()
  } catch { }
}

async function refreshTasks() {
  try {
    await Promise.all([fetchPaginated(), fetchStats()])
    if (hasRunning.value) { startPolling() } else { stopPolling() }
  } catch (err) { console.error('刷新失败:', err); Toast.error('刷新任务失败') }
}

// 筛选条件变化时重置到第一页并重新获取
watch([statusFilter, typeFilter, searchQuery], () => {
  currentPage.value = 1
  fetchPaginated()
  fetchStats()
})

watch(currentPage, () => { fetchPaginated() })

function startPolling() { if (!pollTimer) pollTimer = setInterval(refreshTasks, 5000) }
function stopPolling() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null } }

onMounted(() => refreshTasks())
onUnmounted(() => stopPolling())
</script>

<style>
.create-dialog .dialog-form .task-input textarea {
  font-family: inherit;
}
</style>

<style scoped>
.task-page {
  padding: 28px 32px;
  min-height: 100vh;
  animation: fadeInPage 0.3s ease;
}
@keyframes fadeInPage {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}

.task-page .page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 24px;
}
.task-page .header-left {
  display: flex;
  align-items: baseline;
  gap: 12px;
}
.task-page .header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.task-page .page-title {
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.5px;
}
.task-page .task-count {
  font-size: 14px;
  color: var(--text-muted);
  background: var(--hover-bg);
  padding: 3px 10px;
  border-radius: 20px;
}
.live-indicator {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 700;
  color: var(--success);
  letter-spacing: 0.5px;
  background: rgba(45, 164, 78, 0.08);
  padding: 3px 10px;
  border-radius: 20px;
}
.live-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--success);
  animation: livePulse 1.5s ease-in-out infinite;
}
@keyframes livePulse {
  0%, 100% { opacity: 1; box-shadow: 0 0 0 0 rgba(45, 164, 78, 0.4); }
  50% { opacity: 0.6; box-shadow: 0 0 0 4px rgba(45, 164, 78, 0); }
}
.task-page .create-btn {
  font-weight: 600;
  display: flex;
  align-items: center;
}
.task-page .comparison-btn {
  font-weight: 600;
  display: flex;
  align-items: center;
}
.task-page .refresh-btn {
  width: 34px;
  height: 34px;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-color: var(--border-subtle);
  background: var(--card-bg);
  border-radius: 8px;
  color: var(--text-muted);
  transition: all 0.2s;
}
.task-page .refresh-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}

.task-page .type-filter-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
}
.task-page .type-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 14px;
  border: 1px solid var(--border-subtle);
  border-radius: 20px;
  background: var(--card-bg);
  color: var(--text-secondary);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
  white-space: nowrap;
}
.task-page .type-chip:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.task-page .type-chip.active {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent);
  font-weight: 600;
}
.task-page .chip-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}
.task-page .chip-dot-single { background: var(--accent); }
.task-page .chip-dot-multi { background: #10b981; }
.task-page .chip-dot-splan { background: #8b5cf6; }
.task-page .chip-dot-mplan { background: #f59e0b; }
.task-page .chip-dot-comparison { background: #ec4899; }
.task-page .chip-count {
  font-size: 11px;
  color: var(--text-muted);
  background: var(--hover-bg);
  padding: 1px 6px;
  border-radius: 10px;
  min-width: 18px;
  text-align: center;
}
.task-page .type-chip.active .chip-count {
  background: rgba(79, 110, 247, 0.12);
  color: var(--accent);
}

.task-page .stats-row {
  display: flex;
  gap: 12px;
  margin-bottom: 24px;
}
.task-page .stat-card {
  flex: 1;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  padding: 16px 18px;
  display: flex;
  align-items: center;
  gap: 14px;
  cursor: pointer;
  transition: box-shadow 0.2s, transform 0.2s, border-color 0.2s;
}
.task-page .stat-card:hover {
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.06);
  transform: translateY(-1px);
}
.task-page .stat-card.active {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}
.task-page .stat-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.task-page .icon-all {
  background: rgba(79, 110, 247, 0.1);
  color: var(--accent);
}
.task-page .icon-running {
  background: rgba(79, 110, 247, 0.1);
  color: var(--accent);
}
.task-page .icon-pending {
  background: rgba(212, 167, 44, 0.1);
  color: var(--warning);
}
.task-page .icon-done {
  background: rgba(45, 164, 78, 0.1);
  color: var(--success);
}
.task-page .icon-failed {
  background: rgba(207, 34, 46, 0.1);
  color: var(--danger);
}
.task-page .stat-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.task-page .stat-value {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
}
.task-page .stat-label {
  font-size: 13px;
  color: var(--text-muted);
}

.task-page .table-area {
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  overflow: hidden;
}

.ui-table-wrap {
  overflow-x: auto;
}
.ui-table {
  width: 100%;
  border-collapse: collapse;
  cursor: pointer;
}
.ui-table thead th {
  background: var(--bg);
  color: var(--text-muted);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.5px;
  text-transform: uppercase;
  border-bottom: 1px solid var(--border-subtle);
  padding: 12px 14px;
  text-align: left;
  white-space: nowrap;
}
.ui-table tbody tr {
  transition: background 0.15s;
}
.ui-table tbody tr:hover {
  background: var(--hover-bg);
}
.ui-table tbody tr.stripe {
  background: rgba(0, 0, 0, 0.015);
}
.ui-table tbody tr.stripe:hover {
  background: var(--hover-bg);
}
.ui-table tbody td {
  padding: 12px 14px;
  border-bottom: 1px solid var(--border-subtle);
  font-size: 14px;
  color: var(--text-primary);
  vertical-align: middle;
  line-height: 20px;
  height: 44px;
  box-sizing: border-box;
}

.task-table .selection-col {
  width: 40px;
  min-width: 40px;
  max-width: 40px;
  text-align: center;
  padding: 0 8px;
}
.task-table:not(.batch-mode) .selection-col .ui-checkbox {
  opacity: 0;
  pointer-events: none;
}

.task-table .action-col {
  width: 160px;
  min-width: 160px;
  text-align: center;
  padding: 0 12px;
}
.row-action-btn {
  height: 28px;
  padding: 0 12px;
  border: 1px solid var(--border-subtle);
  background: var(--card-bg);
  border-radius: 6px;
  cursor: pointer;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  transition: all 0.15s;
  white-space: nowrap;
}
.row-action-btn:hover {
  color: var(--accent);
  border-color: var(--accent);
  background: var(--accent-soft);
}
.row-action-btn.action-danger {
  color: var(--danger);
  border-color: rgba(207, 34, 46, 0.3);
}
.row-action-btn.action-danger:hover {
  color: var(--danger);
  border-color: var(--danger);
  background: rgba(207, 34, 46, 0.08);
}
.row-action-btn + .row-action-btn {
  margin-left: 6px;
}

.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 0 10px;
  border-radius: 20px;
  font-size: 13px;
  font-weight: 600;
  border: 1px solid;
}
.badge-running {
  background: rgba(79, 110, 247, 0.08);
  color: var(--accent);
  border-color: rgba(79, 110, 247, 0.2);
}
.badge-pending {
  background: rgba(212, 167, 44, 0.08);
  color: var(--warning);
  border-color: rgba(212, 167, 44, 0.2);
}
.badge-completed {
  background: rgba(45, 164, 78, 0.08);
  color: var(--success);
  border-color: rgba(45, 164, 78, 0.2);
}
.badge-cancelled {
  background: rgba(212, 167, 44, 0.08);
  color: var(--warning);
  border-color: rgba(212, 167, 44, 0.2);
}
.badge-failed {
  background: rgba(207, 34, 46, 0.08);
  color: var(--danger);
  border-color: rgba(207, 34, 46, 0.2);
}
.badge-interrupted {
  background: rgba(212, 167, 44, 0.08);
  color: var(--warning);
  border-color: rgba(212, 167, 44, 0.2);
}
.badge-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}
.dot-running {
  background: var(--accent);
  animation: dotPulse 1.5s ease-in-out infinite;
}
.dot-pending { background: var(--warning); }
.dot-completed { background: var(--success); }
.dot-cancelled { background: var(--warning); }
.dot-failed { background: var(--danger); }
.dot-interrupted { background: var(--warning); }
@keyframes dotPulse {
  0%, 100% { box-shadow: 0 0 0 0 rgba(79, 110, 247, 0.4); }
  50% { box-shadow: 0 0 0 4px rgba(79, 110, 247, 0); }
}

.name-cell {
  display: flex;
  align-items: center;
}
.task-name {
  font-weight: 600;
  color: var(--text-primary);
  font-size: 14px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 200px;
  display: inline-block;
}
.source-badge {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
  margin-right: 8px;
  line-height: 16px;
}
.source-single {
  background: rgba(79, 110, 247, 0.1);
  color: var(--accent);
  border: 1px solid rgba(79, 110, 247, 0.2);
}
.source-multi {
  background: rgba(16, 185, 129, 0.1);
  color: #10b981;
  border: 1px solid rgba(16, 185, 129, 0.2);
}
.source-splan {
  background: rgba(139, 92, 246, 0.1);
  color: #8b5cf6;
  border: 1px solid rgba(139, 92, 246, 0.2);
}
.source-mplan {
  background: rgba(245, 158, 11, 0.1);
  color: #f59e0b;
  border: 1px solid rgba(245, 158, 11, 0.2);
}
.source-comparison {
  background: rgba(236, 72, 153, 0.1);
  color: #ec4899;
  border: 1px solid rgba(236, 72, 153, 0.2);
  cursor: pointer;
}
.source-comparison:hover {
  background: rgba(236, 72, 153, 0.18);
}
.task-time {
  color: var(--text-muted);
  font-size: 13px;
  display: block;
  line-height: 20px;
}

.rate-cell {
  display: flex;
  align-items: center;
  gap: 6px;
  position: relative;
  min-width: 90px;
}
.rate-bar {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  border-radius: 4px;
  opacity: 0.12;
  transition: width 0.3s ease;
}
.rate-bar.rate-high { background: var(--success); }
.rate-bar.rate-mid { background: var(--warning); }
.rate-bar.rate-low { background: var(--danger); }
.rate-text {
  position: relative;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
  z-index: 1;
}
.rate-pct {
  position: relative;
  font-size: 12px;
  color: var(--text-muted);
  z-index: 1;
}
.rate-na {
  color: var(--text-muted);
  font-size: 13px;
}
.accuracy-cell {
  display: inline-block;
  font-size: 13px;
  font-weight: 600;
  padding: 2px 10px;
  border-radius: 10px;
}
.acc-high {
  color: var(--success);
  background: rgba(45, 164, 78, 0.08);
}
.acc-mid {
  color: var(--warning);
  background: rgba(212, 167, 44, 0.08);
}
.acc-low {
  color: var(--danger);
  background: rgba(207, 34, 46, 0.08);
}

.task-page .empty-state {
  padding: 80px 32px;
  text-align: center;
}
.task-page .empty-icon {
  width: 60px;
  height: 60px;
  border-radius: 16px;
  background: var(--accent-soft);
  color: var(--accent);
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 auto 20px;
}
.task-page .empty-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 6px;
}
.task-page .empty-desc {
  font-size: 14px;
  color: var(--text-muted);
  margin-bottom: 20px;
}
.empty-create-btn {
  font-weight: 600;
}

.submit-btn {
  font-weight: 600;
}

.task-page .float-bar {
  position: fixed;
  top: 16px;
  left: calc(16% + (100% - 16%) * 0.5);
  transform: translateX(-50%);
  width: calc((100% - 16%) * 0.8);
  z-index: 100;
  animation: slideDown 0.2s ease;
}
.task-page .float-bar-inner {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 12px 20px;
  background: var(--card-bg);
  border: 1px solid var(--accent);
  border-radius: 10px;
  box-shadow: 0 4px 16px rgba(0,0,0,0.1);
}
.task-page .float-bar-count {
  font-size: 15px;
  color: var(--text-primary);
}
.task-page .float-bar-count strong {
  color: var(--accent);
  font-weight: 700;
}
@keyframes slideDown {
  from { opacity: 0; translate: 0 -8px; }
  to { opacity: 1; translate: 0 0; }
}

.task-page .search-bar {
  margin-bottom: 20px;
}
.task-page .search-wrap {
  position: relative;
  max-width: 320px;
}
.task-page .search-icon {
  position: absolute;
  left: 12px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-muted);
  pointer-events: none;
}
.task-page .search-field {
  width: 100%;
  height: 36px;
  padding: 0 36px 0 36px;
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  background: var(--card-bg);
  color: var(--text-primary);
  font-size: 14px;
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s;
}
.task-page .search-field::placeholder { color: #b0b8c1; }
.task-page .search-field:focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}
.task-page .search-clear {
  position: absolute;
  right: 8px;
  top: 50%;
  transform: translateY(-50%);
  width: 22px;
  height: 22px;
  border: none;
  background: var(--hover-bg);
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: var(--text-muted);
  transition: background 0.15s;
}
.task-page .search-clear:hover { background: var(--border-subtle); }

.row-action-btn.action-stop:hover {
  color: var(--warning);
  border-color: var(--warning);
  background: rgba(212, 167, 44, 0.08);
}
</style>
