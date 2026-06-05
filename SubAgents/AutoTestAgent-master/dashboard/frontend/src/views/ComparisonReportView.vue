<template>
  <div class="comparison-report-page">
    <div v-if="loading && !group" class="loading-state">
      <IconLoading :size="32" class="icon-spin" />
      <p>加载中...</p>
    </div>

    <template v-else-if="group">
      <section class="report-header-card">
        <header class="card-header">
          <div class="header-left">
            <button class="nav-back-btn" @click="goBack">
              <IconArrowLeft :size="16" />
              <span>返回列表</span>
            </button>
            <h1 class="page-title">{{ group.group_name || '对比报告' }}</h1>
            <UiTag :type="groupStatusType" size="small" effect="dark">{{ groupStatusText }}</UiTag>
          </div>
          <div class="header-right">
            <div class="header-meta">
              <div class="meta-chip">
                <IconCalendar :size="14" />
                <span class="meta-k">创建</span>
                <span class="meta-v">{{ formatDate(group.created_at) }}</span>
              </div>
              <div class="meta-chip">
                <span class="meta-k">变体</span>
                <span class="meta-v meta-v-bold">{{ group.variant_configs.length }}</span>
              </div>
              <div class="meta-chip">
                <span class="meta-k">任务</span>
                <span class="meta-v meta-v-bold">{{ group.task_ids.length }}</span>
              </div>
            </div>
            <div class="header-actions">
              <UiButton type="danger" size="small" @click="handleDelete">删除</UiButton>
            </div>
          </div>
        </header>
      </section>

      <section v-if="reportError" class="error-section">
        <div class="error-card">
          <p>{{ reportError }}</p>
          <UiButton size="small" @click="fetchReport">重试</UiButton>
        </div>
      </section>

      <template v-if="report">
        <section class="summary-section">
          <h2 class="section-title">变体概览</h2>
          <div class="table-wrap">
            <table class="ui-table">
              <thead>
                <tr>
                  <th>变体名称</th>
                  <th>状态</th>
                  <th>通过率</th>
                  <th>通过 / 总数</th>
                  <th>失败</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="s in report.summary" :key="s.task_id">
                  <td class="variant-name-cell">{{ s.variant_name }}</td>
                  <td>
                    <UiTag :type="taskStatusType(s.status)" size="small">{{ taskStatusText(s.status) }}</UiTag>
                  </td>
                  <td>
                    <span :class="['rate-value', rateClass(s.pass_rate)]">{{ s.pass_rate }}%</span>
                  </td>
                  <td class="count-cell">{{ s.pass_count }} / {{ s.total_cases }}</td>
                  <td class="count-cell fail-count">{{ s.fail_count }}</td>
                  <td>
                    <router-link :to="{ name: 'task-detail', params: { id: s.task_id } }" class="detail-link">
                      查看详情
                    </router-link>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section class="detail-section">
          <h2 class="section-title">用例对比</h2>
          <div class="table-wrap">
            <table class="ui-table case-table">
              <thead>
                <tr>
                  <th class="col-index">#</th>
                  <th class="col-case">用例名称</th>
                  <th v-for="s in report.summary" :key="s.variant_name" class="col-variant">
                    {{ s.variant_name }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(cc, idx) in report.case_comparisons" :key="cc.case_name + idx">
                  <td class="col-index">{{ idx + 1 }}</td>
                  <td class="col-case" :title="cc.case_name">{{ cc.case_name }}</td>
                  <td v-for="s in report.summary" :key="s.variant_name" class="col-variant">
                    <template v-if="getVariantResult(cc, s.variant_name)">
                      <span :class="['case-status', `status-${getVariantResult(cc, s.variant_name)!.status?.toLowerCase()}`]">
                        {{ getVariantResult(cc, s.variant_name)!.status || '-' }}
                      </span>
                      <span v-if="getVariantResult(cc, s.variant_name)!.duration" class="case-duration">
                        {{ getVariantResult(cc, s.variant_name)!.duration }}s
                      </span>
                    </template>
                    <span v-else class="case-status status-empty">-</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>

      <div v-else-if="loadingReport" class="loading-state">
        <IconLoading :size="32" class="icon-spin" />
        <p>加载报告数据...</p>
      </div>
    </template>

    <div v-else class="loading-state">
      <p>未找到对比组数据</p>
      <UiButton size="small" @click="goBack">返回列表</UiButton>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { UiButton, UiTag, IconArrowLeft, IconLoading, IconCalendar, Toast, confirm } from '@/ui'
import { getComparisonGroup, getComparisonReport, deleteComparisonGroup } from '@/api'
import type { ComparisonGroup } from '@/types'

interface VariantSummary {
  variant_name: string
  status: string
  pass_count: number
  fail_count: number
  total_cases: number
  pass_rate: number
  task_id: string
}

interface VariantCaseResult {
  variant_name: string
  status: string
  duration: number | null
  reason: string | null
}

interface CaseComparison {
  case_name: string
  variants: VariantCaseResult[]
}

interface ComparisonReport {
  summary: VariantSummary[]
  case_comparisons: CaseComparison[]
}

const props = defineProps<{ groupId: string }>()
const router = useRouter()

const group = ref<ComparisonGroup | null>(null)
const report = ref<ComparisonReport | null>(null)
const loading = ref(true)
const loadingReport = ref(false)
const reportError = ref<string | null>(null)

const groupStatusType = computed(() => {
  const map: Record<string, string> = { pending: 'warning', running: 'primary', completed: 'success', partial: 'warning', failed: 'danger' }
  return map[group.value?.status || ''] || 'info'
})

const groupStatusText = computed(() => {
  const map: Record<string, string> = { pending: '等待执行', running: '正在执行', completed: '已完成', partial: '部分完成', failed: '执行失败' }
  return map[group.value?.status || ''] || group.value?.status || ''
})

function taskStatusType(status: string): string {
  const map: Record<string, string> = { pending: 'warning', running: 'primary', completed: 'success', cancelled: 'warning', failed: 'danger', interrupted: 'warning' }
  return map[status] || 'info'
}

function taskStatusText(status: string): string {
  const map: Record<string, string> = { pending: '等待执行', running: '正在执行', completed: '执行完成', cancelled: '用户取消', failed: '执行失败', interrupted: '已中断' }
  return map[status] || status
}

function rateClass(rate: number): string {
  if (rate >= 80) return 'rate-success'
  if (rate >= 50) return 'rate-warning'
  return 'rate-danger'
}

function formatDate(iso: string): string {
  try {
    const d = new Date(iso)
    return `${d.getMonth() + 1}/${d.getDate()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  } catch { return iso }
}

function getVariantResult(cc: CaseComparison, variantName: string): VariantCaseResult | undefined {
  return cc.variants.find(v => v.variant_name === variantName)
}

async function fetchGroup() {
  try {
    const data = await getComparisonGroup(props.groupId)
    group.value = data.group
  } catch (err) {
    console.error('获取对比组失败:', err)
    group.value = null
  } finally {
    loading.value = false
  }
}

async function fetchReport() {
  reportError.value = null
  loadingReport.value = true
  try {
    const data = await getComparisonReport(props.groupId)
    report.value = data as ComparisonReport
  } catch (err: any) {
    reportError.value = err?.response?.data?.detail || '获取报告数据失败'
    console.error('获取对比报告失败:', err)
  } finally {
    loadingReport.value = false
  }
}

async function handleDelete() {
  try { await confirm('确定要删除此对比组吗？', '关联的任务数据也将被删除，此操作不可撤销。') } catch { return }
  try {
    await deleteComparisonGroup(props.groupId, true)
    Toast.success('对比组已删除')
    router.push({ name: 'tasks' })
  } catch (err) {
    console.error('删除对比组失败:', err)
    Toast.error('删除失败')
  }
}

function goBack() {
  router.push({ name: 'tasks' })
}

onMounted(async () => {
  await fetchGroup()
  if (group.value) {
    await fetchReport()
  }
})
</script>

<style scoped>
.comparison-report-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 20px 24px;
  box-sizing: border-box;
  overflow-y: auto;
}

.report-header-card {
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  overflow: hidden;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
  flex-shrink: 0;
  margin-bottom: 20px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 24px;
  gap: 20px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: 1;
  min-width: 0;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-shrink: 0;
}

.header-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.nav-back-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  background: transparent;
  border: 1px solid var(--border-subtle);
  border-radius: 7px;
  cursor: pointer;
  color: var(--text-muted);
  font-size: 13px;
  font-weight: 500;
  transition: all 0.2s ease;
  flex-shrink: 0;
  white-space: nowrap;
}

.nav-back-btn:hover {
  color: var(--accent);
  border-color: var(--accent);
  background: var(--accent-soft);
}

.page-title {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 400px;
}

.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  background: var(--bg);
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  font-size: 13px;
  color: var(--text-secondary);
}

.meta-k {
  color: var(--text-muted);
  font-size: 11px;
  font-weight: 600;
}

.meta-v {
  color: var(--text-primary);
  font-size: 13px;
}

.meta-v-bold {
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.section-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-primary);
  margin-bottom: 14px;
}

.summary-section,
.detail-section {
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  padding: 20px 24px;
  margin-bottom: 20px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
}

.table-wrap {
  overflow-x: auto;
}

.ui-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.ui-table th {
  text-align: left;
  padding: 10px 12px;
  font-weight: 600;
  color: var(--text-muted);
  font-size: 12px;
  border-bottom: 1px solid var(--border-subtle);
  white-space: nowrap;
}

.ui-table td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--border-subtle);
  color: var(--text-primary);
}

.ui-table tbody tr:last-child td {
  border-bottom: none;
}

.ui-table tbody tr:hover {
  background: var(--hover-bg, rgba(0, 0, 0, 0.02));
}

.variant-name-cell {
  font-weight: 600;
}

.count-cell {
  font-variant-numeric: tabular-nums;
}

.fail-count {
  color: var(--danger);
}

.rate-value {
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.rate-success { color: var(--success); }
.rate-warning { color: var(--warning); }
.rate-danger { color: var(--danger); }

.detail-link {
  color: var(--accent);
  text-decoration: none;
  font-weight: 500;
}

.detail-link:hover {
  text-decoration: underline;
}

.col-index {
  width: 40px;
  text-align: center;
  color: var(--text-muted);
}

.col-case {
  min-width: 200px;
  max-width: 300px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.col-variant {
  min-width: 100px;
  text-align: center;
}

.case-status {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
}

.status-pass {
  background: rgba(45, 164, 78, 0.1);
  color: var(--success);
}

.status-fail {
  background: rgba(207, 34, 46, 0.1);
  color: var(--danger);
}

.status-pending,
.status-running {
  background: rgba(59, 130, 246, 0.1);
  color: var(--accent);
}

.status-cancelled,
.status-interrupted {
  background: rgba(0, 0, 0, 0.05);
  color: var(--text-muted);
}

.status-empty {
  color: var(--text-muted);
}

.case-duration {
  display: block;
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}

.error-section {
  margin-bottom: 20px;
}

.error-card {
  background: rgba(207, 34, 46, 0.05);
  border: 1px solid rgba(207, 34, 46, 0.2);
  border-radius: 10px;
  padding: 16px 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.error-card p {
  margin: 0;
  color: var(--danger);
  font-size: 14px;
}

.loading-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 100px 32px;
  color: var(--text-muted);
  gap: 12px;
}

.loading-state p {
  font-size: 15px;
  margin: 0;
}

.icon-spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
