<template>
  <div class="plan-page">
    <transition name="float-bar">
      <div v-if="setBatchMode" class="float-bar">
        <div class="float-bar-inner">
          <span class="float-bar-count">已选 <strong>{{ selectedResourceFilenames.length }}</strong> 个</span>
          <UiButton size="small" @click="selectAllResources" title="选择所有用例集">全选</UiButton>
          <UiButton type="danger" size="small" :disabled="selectedResourceFilenames.length === 0" @click="batchDeleteResources" title="删除选中的用例集">删除</UiButton>
          <UiButton size="small" @click="exitSetBatchMode" title="取消批量选择模式">取消</UiButton>
        </div>
      </div>
    </transition>

    <div class="page-header">
      <div class="header-left">
        <h1 class="page-title">执行计划</h1>
        <span class="count-tag">{{ resources.length }} plans</span>
      </div>
      <div class="header-right">
        <UiButton @click="setBatchMode ? exitSetBatchMode() : (setBatchMode = true)" :title="setBatchMode ? '退出批量选择模式' : '进入批量选择模式'">
          {{ setBatchMode ? '取消选择' : '批量选择' }}
        </UiButton>
        <UiButton class="refresh-btn" :loading="loadingResources" @click="fetchResources" title="刷新用例集列表">
          <svg width="15" height="15" viewBox="0 0 15 15" fill="none"><path d="M1.5 7.5a6 6 0 0 1 10.2-4.3M13.5 7.5a6 6 0 0 1-10.2 4.3" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/><path d="M11.7 1v2.2H9.5M3.3 14v-2.2h2.2" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </UiButton>
        <UiButton type="primary" class="create-btn" @click="createDialogVisible = true" title="创建新的用例集">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style="margin-right:4px"><path d="M7 1v12M1 7h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          新增用例集
        </UiButton>
      </div>
    </div>

    <div class="stats-row">
      <div class="stat-card">
        <div class="stat-icon icon-plans">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><path d="M2 4a2 2 0 0 1 2-2h3l2 2h5a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V4z" stroke="currentColor" stroke-width="1.5"/></svg>
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ resources.length }}</span>
          <span class="stat-label">用例集</span>
        </div>
      </div>
      <div class="stat-card">
        <div class="stat-icon icon-cases">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><rect x="3" y="2" width="12" height="14" rx="2" stroke="currentColor" stroke-width="1.5"/><path d="M6 6h6M6 9h6M6 12h3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ totalCases }}</span>
          <span class="stat-label">总用例数</span>
        </div>
      </div>
      <div class="stat-card">
        <div class="stat-icon icon-bundles">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><rect x="2" y="2" width="6" height="6" rx="1.5" stroke="currentColor" stroke-width="1.5"/><rect x="10" y="2" width="6" height="6" rx="1.5" stroke="currentColor" stroke-width="1.5"/><rect x="2" y="10" width="6" height="6" rx="1.5" stroke="currentColor" stroke-width="1.5"/><rect x="10" y="10" width="6" height="6" rx="1.5" stroke="currentColor" stroke-width="1.5"/></svg>
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ totalBundles }}</span>
          <span class="stat-label">涉及应用</span>
        </div>
      </div>
      <div class="stat-card">
        <div class="stat-icon icon-avg">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><path d="M2 14l4-5 3 3 4-6 3 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ avgCases }}</span>
          <span class="stat-label">平均用例/集</span>
        </div>
      </div>
    </div>

    <div v-if="resources.length > 0" class="filter-bar">
      <div class="search-wrap">
        <svg class="search-icon" width="15" height="15" viewBox="0 0 15 15" fill="none"><circle cx="6.5" cy="6.5" r="5" stroke="currentColor" stroke-width="1.4"/><path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>
        <input v-model="searchQuery" type="text" placeholder="搜索用例集名称..." class="search-field" />
        <button v-if="searchQuery" class="search-clear" @click="searchQuery = ''" title="清除搜索">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 2l8 8M10 2l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
        </button>
      </div>
    </div>

    <div v-if="loadingResources && resources.length === 0" class="loading-state">
      <div class="loading-spinner"></div>
      <p>加载中...</p>
    </div>

    <div v-else-if="filteredResources.length > 0" class="resource-grid">
      <div
        v-for="(r, idx) in paginatedResources"
        :key="r.filename"
        :class="['resource-card', { selected: selectedResourceFilenames.includes(r.filename) }]"
        :style="{ animationDelay: `${idx * 40}ms` }"
        @click="onResourceRowClick(r)"
      >
        <div v-if="setBatchMode" class="card-checkbox" @click.stop>
          <UiCheckbox :model-value="selectedResourceFilenames.includes(r.filename)" @change="(val: boolean) => toggleResourceRow(r, val)" />
        </div>
        <div class="card-accent" :style="{ background: getCardColor(r.category) }"></div>

        <div class="card-top-row">
          <div class="card-icon" :style="{ background: getCardColor(r.category) + '14', color: getCardColor(r.category) }">
            {{ r.category.charAt(0).toUpperCase() }}
          </div>
          <div class="card-title-area">
            <h3 class="card-category">{{ r.category }}</h3>
            <span class="card-filename">{{ r.filename }}</span>
          </div>
          <div class="card-actions-top">
          </div>
        </div>

        <div class="card-stats-row">
          <div class="card-stat">
            <span class="card-stat-value">{{ r.total_cases }}</span>
            <span class="card-stat-label">用例</span>
          </div>
          <div class="card-stat-sep"></div>
          <div class="card-stat">
            <span class="card-stat-value">{{ r.total_runs || 0 }}</span>
            <span class="card-stat-label">执行</span>
          </div>
          <div class="card-stat-sep"></div>
          <div class="card-stat">
            <span class="card-stat-value" :class="getPassRateClass(r.pass_rate)">{{ r.pass_rate || 0 }}%</span>
            <span class="card-stat-label">通过率</span>
          </div>
          <div class="card-stat-sep"></div>
          <div class="card-stat card-stat-bar">
            <div class="card-mini-bar" :style="{ width: getBarWidth(r.total_cases) + '%', background: getCardColor(r.category) }"></div>
          </div>
        </div>

        <div class="card-exec-info" v-if="r.last_run_status">
          <span class="exec-status-dot" :class="getStatusDotClass(r.last_run_status)"></span>
          <span class="exec-info-text">
            上次{{ r.last_run_status === 'PASS' ? '通过' : r.last_run_status === 'FAIL' ? '失败' : '执行' }}
            <span v-if="r.last_run_time" class="exec-time">{{ formatTimeAgo(r.last_run_time) }}</span>
          </span>
        </div>
        <div class="card-exec-info card-exec-never" v-else>
          <span class="exec-info-text">尚未执行</span>
        </div>

        <div class="card-footer">
          <button class="card-footer-btn" @click.stop="editReadonly = false; editResource = r; editDialogVisible = true" title="编辑用例集">
            <svg width="13" height="13" viewBox="0 0 14 14" fill="none"><path d="M10.5 1.5l2 2L4 12H2v-2l8.5-8.5z" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
            编辑
          </button>
          <button class="card-footer-btn card-footer-btn-primary" @click.stop="startExecution(r)" title="执行用例集">
            <svg width="13" height="13" viewBox="0 0 14 14" fill="none"><path d="M3 1.5l9 5.5-9 5.5V1.5z" fill="currentColor"/></svg>
            执行
          </button>
          <button class="card-footer-btn" @click.stop="editReadonly = true; editResource = r; editDialogVisible = true" title="查看用例详情">
            <svg width="13" height="13" viewBox="0 0 14 14" fill="none"><circle cx="7" cy="7" r="5.5" stroke="currentColor" stroke-width="1.2"/><path d="M7 4.5v3M7 9.5h.01" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>
            查看用例
          </button>
        </div>
      </div>
    </div>

    <UiPagination v-if="filteredResources.length > 0" :total="totalResources" :page-size="pageSize" v-model:current-page="currentPage" />

    <div v-if="!loadingResources && filteredResources.length === 0" class="empty-state">
        <div class="empty-icon">
          <svg width="28" height="28" viewBox="0 0 28 28" fill="none"><path d="M4 8a3 3 0 0 1 3-3h4l3 3h7a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V8z" stroke="currentColor" stroke-width="1.5"/><path d="M10 16h8M10 19h5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
        </div>
        <p class="empty-title">暂无用例集</p>
        <p class="empty-desc">点击「新增用例集」从测试用例中挑选创建</p>
        <UiButton type="primary" @click="createDialogVisible = true" class="empty-create-btn" title="创建新的用例集">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style="margin-right:4px"><path d="M7 1v12M1 7h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          新增用例集
        </UiButton>
      </div>

    <PlanExecDialog
      v-model="execDialogVisible"
      :resource="selectedResource"
      @executed="onExecuted"
    />

    <PlanBatchExecDialog
      v-model="batchExecDialogVisible"
      :resources="resources"
      :selected-filenames="selectedResourceFilenames"
      @executed="onBatchExecuted"
    />

    <PlanCreateDialog
      v-model="createDialogVisible"
      @created="fetchResources"
    />

    <PlanEditDialog
      v-model="editDialogVisible"
      :resource="editResource"
      :readonly="editReadonly"
      @updated="fetchResources"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { UiButton, UiCheckbox, UiPagination, Toast, confirm } from '@/ui'
import { listPlanResources, listPlanResourcesPaginated, deletePlanResource } from '@/api'
import type { PlanResource, TaskStatus } from '@/types'
import PlanExecDialog from '@/components/plan/PlanExecDialog.vue'
import PlanBatchExecDialog from '@/components/plan/PlanBatchExecDialog.vue'
import PlanCreateDialog from '@/components/plan/PlanCreateDialog.vue'
import PlanEditDialog from '@/components/plan/PlanEditDialog.vue'

const router = useRouter()
const resources = ref<PlanResource[]>([])
const loadingResources = ref(false)
const execDialogVisible = ref(false)
const batchExecDialogVisible = ref(false)
const createDialogVisible = ref(false)
const editDialogVisible = ref(false)
const editReadonly = ref(false)
const selectedResource = ref<PlanResource | null>(null)
const editResource = ref<PlanResource | null>(null)
const selectedResourceFilenames = ref<string[]>([])
const setBatchMode = ref(false)
const searchQuery = ref('')
const currentPage = ref(1)
const pageSize = 12
const totalResources = ref(0)

const CARD_COLORS = ['#4f6ef7', '#e85d04', '#2da44e', '#9333ea', '#d4a72c', '#0891b2', '#dc2626', '#7c3aed']

function hashStr(s: string): number {
  let h = 0
  for (let i = 0; i < s.length; i++) h = s.charCodeAt(i) + ((h << 5) - h)
  return Math.abs(h)
}

function getCardColor(s: string): string {
  return CARD_COLORS[hashStr(s) % CARD_COLORS.length]
}

const maxCases = computed(() => Math.max(...resources.value.map(r => r.total_cases), 1))
function getBarWidth(cases: number): number {
  return Math.max(8, (cases / maxCases.value) * 100)
}

function getPassRateClass(rate?: number): string {
  if (!rate) return ''
  if (rate >= 80) return 'rate-good'
  if (rate >= 50) return 'rate-warn'
  return 'rate-bad'
}

function getStatusDotClass(status?: string | null): string {
  if (status === 'PASS') return 'dot-pass'
  if (status === 'FAIL') return 'dot-fail'
  return 'dot-unknown'
}

function formatTimeAgo(timeStr?: string | null): string {
  if (!timeStr) return ''
  const now = new Date()
  const time = new Date(timeStr)
  const diffMs = now.getTime() - time.getTime()
  const diffMin = Math.floor(diffMs / 60000)
  const diffHour = Math.floor(diffMs / 3600000)
  const diffDay = Math.floor(diffMs / 86400000)

  if (diffMin < 1) return '刚刚'
  if (diffMin < 60) return `${diffMin}分钟前`
  if (diffHour < 24) return `${diffHour}小时前`
  if (diffDay < 30) return `${diffDay}天前`
  return `${Math.floor(diffDay / 30)}月前`
}

const totalCases = computed(() => resources.value.reduce((sum, r) => sum + r.total_cases, 0))
const totalBundles = computed(() => {
  const set = new Set<string>()
  resources.value.forEach(r => r.bundles.forEach(b => set.add(b)))
  return set.size
})
const avgCases = computed(() => resources.value.length > 0 ? Math.round(totalCases.value / resources.value.length) : 0)

const filteredResources = computed(() => {
  if (!searchQuery.value) return resources.value
  const q = searchQuery.value.toLowerCase()
  return resources.value.filter(r =>
    r.category.toLowerCase().includes(q) ||
    r.filename.toLowerCase().includes(q) ||
    r.bundles.some(b => b.toLowerCase().includes(q))
  )
})

const paginatedResources = computed(() => filteredResources.value)

watch(searchQuery, () => { currentPage.value = 1 })

function toggleResourceRow(row: PlanResource, checked: boolean) {
  if (checked) {
    if (!selectedResourceFilenames.value.includes(row.filename)) selectedResourceFilenames.value.push(row.filename)
  } else {
    selectedResourceFilenames.value = selectedResourceFilenames.value.filter(f => f !== row.filename)
  }
}

function selectAllResources() {
  selectedResourceFilenames.value = resources.value.map(r => r.filename)
}

function exitSetBatchMode() {
  setBatchMode.value = false
  selectedResourceFilenames.value = []
}

function onResourceRowClick(row: PlanResource) {
  if (setBatchMode.value) {
    toggleResourceRow(row, !selectedResourceFilenames.value.includes(row.filename))
    return
  }
  editReadonly.value = true
  editResource.value = row
  editDialogVisible.value = true
}

function startExecution(row: PlanResource) {
  selectedResource.value = row
  execDialogVisible.value = true
}

function onExecuted(task: TaskStatus) {
  Toast.success('任务已提交')
  router.push({ name: 'task-detail', params: { id: task.task_id } })
}

function onBatchExecuted(task: TaskStatus | null) {
  Toast.success(`已提交 ${selectedResourceFilenames.value.length} 个执行任务`)
  exitSetBatchMode()
  if (task) {
    router.push({ name: 'task-detail', params: { id: task.task_id } })
  } else {
    router.push({ name: 'tasks' })
  }
}

async function batchDeleteResources() {
  if (selectedResourceFilenames.value.length === 0) return
  try {
    await confirm(`确定删除 ${selectedResourceFilenames.value.length} 个用例集文件？删除后不可恢复`)
  } catch { return }
  try {
    for (const filename of selectedResourceFilenames.value) {
      await deletePlanResource(filename)
    }
    Toast.success(`已删除 ${selectedResourceFilenames.value.length} 个用例集`)
    exitSetBatchMode()
    await fetchResources()
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '删除失败')
  }
}

async function fetchResources() {
  loadingResources.value = true
  try {
    const result = await listPlanResourcesPaginated(currentPage.value, pageSize)
    resources.value = result.items
    totalResources.value = result.total
  } catch (err) { console.error('加载资源失败:', err); Toast.error('加载资源失败') }
  finally { loadingResources.value = false }
}

watch(currentPage, () => { fetchResources() })

onMounted(() => fetchResources())
</script>

<style>
.plan-page {
  padding: 28px 32px;
  min-height: 100vh;
  animation: fadeInPage 0.3s ease;
}
@keyframes fadeInPage {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}

.plan-page .page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 24px;
}
.plan-page .header-left {
  display: flex;
  align-items: baseline;
  gap: 12px;
}
.plan-page .header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.plan-page .page-title {
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.5px;
}
.plan-page .count-tag {
  font-size: 14px;
  color: var(--text-muted);
  background: var(--hover-bg);
  padding: 3px 10px;
  border-radius: 20px;
}
.plan-page .create-btn {
  font-weight: 600;
  display: flex;
  align-items: center;
}
.plan-page .refresh-btn {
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
.plan-page .refresh-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}

.plan-page .stats-row {
  display: flex;
  gap: 12px;
  margin-bottom: 20px;
}
.plan-page .stat-card {
  flex: 1;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  padding: 16px 18px;
  display: flex;
  align-items: center;
  gap: 14px;
  transition: box-shadow 0.2s, transform 0.2s;
}
.plan-page .stat-card:hover {
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.06);
  transform: translateY(-1px);
}
.plan-page .stat-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.plan-page .icon-plans { background: rgba(79, 110, 247, 0.1); color: var(--accent); }
.plan-page .icon-cases { background: rgba(45, 164, 78, 0.1); color: var(--success); }
.plan-page .icon-bundles { background: rgba(212, 167, 44, 0.1); color: var(--warning); }
.plan-page .icon-avg { background: rgba(168, 85, 247, 0.1); color: #a855f7; }
.plan-page .stat-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.plan-page .stat-value {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
}
.plan-page .stat-label {
  font-size: 13px;
  color: var(--text-muted);
}

.plan-page .filter-bar {
  margin-bottom: 20px;
}
.search-wrap {
  position: relative;
  max-width: 320px;
}
.search-icon {
  position: absolute;
  left: 12px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-muted);
  pointer-events: none;
}
.search-field {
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
.search-field::placeholder {
  color: #b0b8c1;
}
.search-field:focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}
.search-clear {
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
.search-clear:hover {
  background: var(--border-subtle);
}

.loading-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 100px 0;
  color: var(--text-muted);
  gap: 14px;
}
.loading-spinner {
  width: 28px;
  height: 28px;
  border: 3px solid var(--border-subtle);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}

.resource-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 16px;
}

.resource-card {
  position: relative;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 16px;
  padding: 22px;
  cursor: pointer;
  transition: all 0.22s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  gap: 18px;
  animation: cardFadeIn 0.35s ease both;
}
@keyframes cardFadeIn {
  from { opacity: 0; transform: translateY(10px); }
  to { opacity: 1; transform: translateY(0); }
}
.resource-card:hover {
  border-color: color-mix(in srgb, var(--accent) 40%, var(--border-subtle));
  box-shadow: 0 8px 28px rgba(79, 110, 247, 0.08), 0 1px 3px rgba(0, 0, 0, 0.04);
  transform: translateY(-2px);
}
.resource-card.selected {
  border-color: var(--accent);
  background: color-mix(in srgb, var(--accent) 3%, var(--card-bg));
  box-shadow: 0 0 0 2px var(--accent-soft), 0 4px 16px rgba(79, 110, 247, 0.1);
}

.card-accent {
  position: absolute;
  top: 0;
  left: 16px;
  right: 16px;
  height: 4px;
  border-radius: 0 0 4px 4px;
  opacity: 0.4;
  transition: opacity 0.22s ease;
}
.resource-card:hover .card-accent,
.resource-card.selected .card-accent {
  opacity: 1;
}

.card-checkbox {
  position: absolute;
  top: 14px;
  right: 14px;
  z-index: 2;
}

.card-top-row {
  display: flex;
  align-items: flex-start;
  gap: 14px;
}
.card-icon {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 800;
  font-size: 19px;
  flex-shrink: 0;
  letter-spacing: -0.5px;
}
.card-title-area {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  flex: 1;
}
.card-category {
  font-size: 17px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.3px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.card-filename {
  font-size: 12px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.card-actions-top {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 6px;
}

.card-stats-row {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 14px 16px;
  background: var(--bg);
  border-radius: 12px;
}
.card-stat {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.card-stat-value {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1;
}
.card-stat-label {
  font-size: 12px;
  color: var(--text-muted);
  font-weight: 500;
}
.card-stat-sep {
  width: 1px;
  height: 32px;
  background: var(--border-subtle);
}
.card-stat-bar {
  flex: 1;
  min-width: 60px;
}
.card-mini-bar {
  height: 4px;
  border-radius: 2px;
  transition: width 0.5s cubic-bezier(0.4, 0, 0.2, 1);
  opacity: 0.6;
}

.card-exec-info {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: var(--bg);
  border-radius: 10px;
}
.card-exec-never {
  opacity: 0.6;
}
.exec-status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.exec-status-dot.dot-pass { background: var(--success); }
.exec-status-dot.dot-fail { background: var(--danger); }
.exec-status-dot.dot-unknown { background: var(--text-muted); }
.exec-info-text {
  font-size: 13px;
  color: var(--text-secondary);
}
.exec-time {
  color: var(--text-muted);
  font-size: 12px;
}

.rate-good { color: var(--success); }
.rate-warn { color: var(--warning); }
.rate-bad { color: var(--danger); }

.card-footer {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-top: 16px;
  border-top: 1px solid var(--border-subtle);
}
.card-footer-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
  border: 1px solid var(--border-subtle);
  background: transparent;
  color: var(--text-muted);
}
.card-footer-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-soft);
}
.card-footer-btn-primary {
  border-color: var(--accent);
  background: var(--accent);
  color: #fff;
}
.card-footer-btn-primary:hover {
  background: color-mix(in srgb, var(--accent) 85%, #000);
  color: #fff;
}

.plan-page .empty-state {
  padding: 80px 32px;
  text-align: center;
}
.plan-page .empty-icon {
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
.plan-page .empty-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 6px;
}
.plan-page .empty-desc {
  font-size: 14px;
  color: var(--text-muted);
  margin-bottom: 20px;
}
.empty-create-btn {
  font-weight: 600;
}

.plan-page .float-bar {
  position: fixed;
  top: 16px;
  left: calc(16% + (100% - 16%) * 0.5);
  transform: translateX(-50%);
  width: calc((100% - 16%) * 0.8);
  z-index: 100;
  animation: slideDown 0.2s ease;
}
.plan-page .float-bar-inner {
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
.plan-page .float-bar-count {
  font-size: 15px;
  color: var(--text-primary);
}
.plan-page .float-bar-count strong {
  color: var(--accent);
  font-weight: 700;
}
@keyframes slideDown {
  from { opacity: 0; translate: 0 -8px; }
  to { opacity: 1; translate: 0 0; }
}
</style>
