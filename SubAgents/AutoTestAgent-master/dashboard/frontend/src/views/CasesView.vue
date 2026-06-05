<template>
  <div class="cases-page">
    <transition name="float-bar">
      <div v-if="batchMode" class="float-bar">
        <div class="float-bar-inner">
          <span class="float-bar-count">已选 <strong>{{ selectedKeys.length }}</strong> 个</span>
          <UiButton size="small" @click="selectAllVisible">全选</UiButton>
          <UiButton type="primary" size="small" :disabled="selectedKeys.length === 0" @click="handleBatchExecute">
            <svg width="12" height="12" viewBox="0 0 14 14" fill="none" style="margin-right:2px"><path d="M3 1.5l9 5.5-9 5.5V1.5z" fill="currentColor"/></svg>
            直接执行
          </UiButton>
          <UiButton type="primary" size="small" :disabled="selectedKeys.length === 0" @click="planDialogVisible = true">
            <span style="display:inline-flex;align-items:center"><svg width="12" height="12" viewBox="0 0 14 14" fill="none"><path d="M7 1v12M1 7h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></span>
            添加到执行计划
          </UiButton>
          <UiButton type="danger" size="small" :disabled="selectedKeys.length === 0" @click="handleBatchDelete">删除</UiButton>
          <UiButton size="small" @click="exitBatchMode">取消</UiButton>
        </div>
      </div>
    </transition>

    <div class="page-header">
      <div class="header-left">
        <h1 class="page-title">测试用例</h1>
        <span class="cases-count">{{ hasFilter ? filteredCases.length + ' / ' + cases.length : cases.length }} cases</span>
      </div>
      <div class="header-right">
        <div class="view-toggle">
          <button :class="['toggle-btn', { active: viewMode === 'table' }]" @click="viewMode = 'table'" title="表格视图">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><rect x="1" y="1" width="14" height="3" rx="1" fill="currentColor"/><rect x="1" y="6.5" width="14" height="3" rx="1" fill="currentColor"/><rect x="1" y="12" width="14" height="3" rx="1" fill="currentColor"/></svg>
          </button>
          <button :class="['toggle-btn', { active: viewMode === 'card' }]" @click="viewMode = 'card'" title="卡片视图">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><rect x="1" y="1" width="6" height="6" rx="1" fill="currentColor"/><rect x="9" y="1" width="6" height="6" rx="1" fill="currentColor"/><rect x="1" y="9" width="6" height="6" rx="1" fill="currentColor"/><rect x="9" y="9" width="6" height="6" rx="1" fill="currentColor"/></svg>
          </button>
        </div>
        <UiButton @click="batchMode ? exitBatchMode() : (batchMode = true)">
          {{ batchMode ? '取消选择' : '批量选择' }}
        </UiButton>
        <UiButton type="primary" class="create-btn" @click="createVisible = true">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style="margin-right:4px"><path d="M7 1v12M1 7h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          新建用例
        </UiButton>
        <UiButton @click="aiImportVisible = true">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" style="margin-right:4px"><path d="M12 2a4 4 0 014 4v1h1a3 3 0 013 3v1a3 3 0 01-3 3h-1v4a4 4 0 01-8 0v-4H7a3 3 0 01-3-3v-1a3 3 0 013-3h1V6a4 4 0 014-4z" stroke="currentColor" stroke-width="1.5"/></svg>
          AI 导入
        </UiButton>
      </div>
    </div>

    <div class="filter-area" :class="{ loaded: !loading && cases.length > 0 }">
      <div class="stats-row">
        <div class="stat-card">
          <div class="stat-icon icon-total">
            <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><rect x="2" y="2" width="14" height="14" rx="3" stroke="currentColor" stroke-width="1.5"/><path d="M6 7h6M6 11h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
          </div>
          <div class="stat-info">
            <span class="stat-value">{{ cases.length }}</span>
            <span class="stat-label">全部用例</span>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon icon-annotated">
            <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="7" stroke="currentColor" stroke-width="1.5"/><path d="M6 9l2 2 4-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </div>
          <div class="stat-info">
            <span class="stat-value">{{ annotatedCount }}<span class="stat-total">/{{ cases.length }}</span></span>
            <span class="stat-label">已标注</span>
          </div>
        </div>
        <div class="stat-card stat-card-multi">
          <div class="stat-icon icon-duration">
            <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="7" stroke="currentColor" stroke-width="1.5"/><path d="M9 5v4l3 2" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
          </div>
          <div class="stat-info-multi">
            <div class="stat-row"><span class="stat-row-value">{{ executionSummary.maxDuration }}</span><span class="stat-row-label">最长</span></div>
            <div class="stat-row"><span class="stat-row-value">{{ executionSummary.minDuration }}</span><span class="stat-row-label">最短</span></div>
            <div class="stat-row"><span class="stat-row-value">{{ executionSummary.avgDuration }}</span><span class="stat-row-label">平均</span></div>
          </div>
        </div>
        <div class="stat-card stat-card-multi">
          <div class="stat-icon icon-token">
            <svg width="18" height="18" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="7" stroke="currentColor" stroke-width="1.5"/><path d="M9 5v8M7 7h4a2 2 0 010 4H7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
          </div>
          <div class="stat-info-multi">
            <div class="stat-row"><span class="stat-row-value">{{ executionSummary.maxTokens }}</span><span class="stat-row-label">最多</span></div>
            <div class="stat-row"><span class="stat-row-value">{{ executionSummary.minTokens }}</span><span class="stat-row-label">最少</span></div>
            <div class="stat-row"><span class="stat-row-value">{{ executionSummary.avgTokens }}</span><span class="stat-row-label">平均</span></div>
          </div>
        </div>
      </div>

      <div class="filter-bar">
        <div class="filter-section">
          <span class="filter-label">领域</span>
          <div class="pill-wrap">
            <div ref="domainsPillGroup" class="pill-group" :class="{ expanded: domainsExpanded }">
              <button v-for="d in domains" :key="d" :class="['pill', { active: filterDomains.includes(d) }]" @click="toggleFilterDomain(d)">{{ d }}</button>
            </div>
            <button v-if="domainsOverflow" class="pill-toggle" @click="domainsExpanded = !domainsExpanded">
              <svg width="12" height="12" viewBox="0 0 12 12" fill="none" :class="{ rotated: domainsExpanded }"><path d="M3 4.5l3 3 3-3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </button>
          </div>
        </div>
        <div class="filter-section">
          <span class="filter-label">应用</span>
          <div class="pill-wrap">
            <div ref="appsPillGroup" class="pill-group" :class="{ expanded: appsExpanded }">
              <button v-for="a in apps" :key="a" :class="['pill', { active: filterApps.includes(a) }]" @click="toggleFilterApp(a)">{{ a }}</button>
            </div>
            <button v-if="appsOverflow" class="pill-toggle" @click="appsExpanded = !appsExpanded">
              <svg width="12" height="12" viewBox="0 0 12 12" fill="none" :class="{ rotated: appsExpanded }"><path d="M3 4.5l3 3 3-3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </button>
          </div>
        </div>
      </div>
    </div>

    <div class="context-menu" v-if="contextMenu.visible" :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px' }" @click.stop>
      <div class="context-menu-item" @click="executeCase">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M3 1.5l9 5.5-9 5.5V1.5z" fill="currentColor"/></svg>
        <span>执行用例</span>
      </div>
      <div class="context-menu-item" @click="viewCaseDetail">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><circle cx="7" cy="7" r="5.5" stroke="currentColor" stroke-width="1.2"/><path d="M7 4.5v3M7 9.5h.01" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>
        <span>查看详情</span>
      </div>
      <div class="context-menu-item" @click="annotateCase">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><circle cx="7" cy="7" r="5.5" stroke="currentColor" stroke-width="1.2"/><path d="M5 7l2 2 3-3" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
        <span>标注</span>
      </div>
    </div>

    <div class="table-area" v-if="viewMode === 'table'">
      <div v-if="cases.length > 0" class="ui-table-wrap">
        <table class="ui-table cases-table" :class="{ 'batch-mode': batchMode }">
          <colgroup>
            <col class="col-select" />
            <col class="col-app" />
            <col class="col-bundle" />
            <col class="col-domain" />
            <col class="col-steps" />
            <col class="col-history" />
            <col class="col-actions" />
          </colgroup>
          <thead>
            <tr>
              <th class="selection-col">
                <div @click.stop>
                  <UiCheckbox :model-value="isAllSelected" :indeterminate="isIndeterminate" @change="toggleAll" />
                </div>
              </th>
              <th>应用</th>
              <th>包名</th>
              <th>领域</th>
              <th>测试用例</th>
              <th class="sortable-header">
                <div class="sort-header-wrap">
                  <span>执行历史</span>
                  <div class="sort-controls">
                    <button class="sort-indicator" :class="{ active: sortBy !== null }" @click.stop="cycleSortOrder" :title="sortTooltip">
                      <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
                        <path d="M5 1L8 4H2L5 1Z" :fill="sortOrder === 'asc' && sortBy ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="1"/>
                        <path d="M5 9L2 6H8L5 9Z" :fill="sortOrder === 'desc' && sortBy ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="1"/>
                      </svg>
                    </button>
                    <div class="sort-dropdown" @click.stop>
                      <button ref="sortTriggerRef" class="sort-dropdown-trigger" @click="toggleSortDropdown" title="选择排序指标">
                        <svg width="10" height="10" viewBox="0 0 10 10" fill="none"><path d="M2 4l3 3 3-3" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
                      </button>
                      <div class="sort-dropdown-menu" v-if="sortDropdownVisible" :style="{ position: 'fixed', top: sortDropdownPos.top + 'px', left: sortDropdownPos.left + 'px' }">
                        <div class="sort-dropdown-item" :class="{ active: sortBy === 'pass_rate' }" @click.stop="setSortBy('pass_rate')">通过率</div>
                        <div class="sort-dropdown-item" :class="{ active: sortBy === 'total_runs' }" @click.stop="setSortBy('total_runs')">运行次数</div>
                        <div class="sort-dropdown-item" :class="{ active: sortBy === 'avg_duration' }" @click.stop="setSortBy('avg_duration')">平均耗时</div>
                        <div class="sort-dropdown-divider"></div>
                        <div class="sort-dropdown-item" @click.stop="clearSort">取消排序</div>
                      </div>
                    </div>
                  </div>
                </div>
              </th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in paginatedCases" :key="getRowKey(row)"
              :class="getRowAnnotationClass(row)"
              @click="onRowClick(row)"
              @contextmenu="onRowContextMenu(row, null, $event)">
              <td class="selection-col">
                <div @click.stop>
                  <UiCheckbox :model-value="selectedKeys.includes(getRowKey(row))" @change="(val: boolean) => toggleRow(row, val)" />
                </div>
              </td>
              <td>
                <span class="app-name">{{ row.app_name }}</span>
              </td>
              <td>
                <span class="bundle-text">{{ row.bundle_name }}</span>
              </td>
              <td>
                <span class="domain-badge" :style="{ background: getDomainColor(row.domain) + '14', color: getDomainColor(row.domain), borderColor: getDomainColor(row.domain) + '30' }">{{ row.domain }}</span>
              </td>
              <td class="col-steps-wrap">
                <span class="steps-text">{{ row.test_steps }}</span>
              </td>
              <td>
                <div v-if="getCaseHistory(row)" class="exec-stats-cell">
                  <span class="exec-stat-item">
                    <span class="exec-stat-label">运行</span>
                    <span class="exec-stat-value">{{ getCaseHistory(row)!.total_runs }}次</span>
                  </span>
                  <span class="exec-stat-item">
                    <span class="exec-stat-label">通过率</span>
                    <span :class="['exec-stat-value', getCaseHistory(row)!.pass_rate >= 80 ? 'text-success' : getCaseHistory(row)!.pass_rate >= 50 ? 'text-warning' : 'text-danger']">
                      {{ getCaseHistory(row)!.pass_rate }}%
                    </span>
                  </span>
                  <span class="exec-stat-item">
                    <span class="exec-stat-label">均耗时</span>
                    <span class="exec-stat-value">{{ formatDuration(getCaseHistory(row)!.avg_duration) }}</span>
                  </span>
                </div>
                <span v-else class="exec-none">-</span>
              </td>
              <td>
                <div class="action-cell" @click.stop>
                  <button class="action-btn action-btn-exec" @click="executeSingleCase(row)" title="执行">
                    <svg width="12" height="12" viewBox="0 0 14 14" fill="none"><path d="M3 1.5l9 5.5-9 5.5V1.5z" fill="currentColor"/></svg>
                    执行
                  </button>
                  <button class="action-btn action-btn-delete" @click="deleteSingleCase(row)" title="删除">
                    <svg width="12" height="12" viewBox="0 0 14 14" fill="none"><path d="M2 4h10M5 4V2.5a.5.5 0 01.5-.5h3a.5.5 0 01.5.5V4M11 4v8a1 1 0 01-1 1H4a1 1 0 01-1-1V4" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>
                    删除
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="cases.length === 0" class="empty-state">
        <div class="empty-icon">
          <svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="3" y="3" width="22" height="22" rx="5" stroke="currentColor" stroke-width="1.5"/><path d="M9 10h10M9 14h7M9 18h10" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
        </div>
        <p class="empty-title">暂无用例数据</p>
        <p class="empty-desc">请点击「新建用例」按钮添加测试用例</p>
        <UiButton type="primary" @click="createVisible = true" class="empty-create-btn">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style="margin-right:4px"><path d="M7 1v12M1 7h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          新建用例
        </UiButton>
      </div>
    </div>

    <UiPagination v-if="cases.length > 0" :total="totalCasesCount" :page-size="pageSize" v-model:current-page="currentPage" />

    <div class="card-grid" v-if="viewMode === 'card' && cases.length > 0">
      <div v-for="row in paginatedCases" :key="getRowKey(row)" class="case-card"
        :class="{ selected: selectedKeys.includes(getRowKey(row)) }"
        @click="batchMode ? onRowClick(row) : null"
        @contextmenu.prevent="onRowContextMenu(row, null, $event)">
        <div class="card-top">
          <div class="card-app-row">
            <span class="card-avatar" :style="{ background: getDomainColor(row.domain) + '18', color: getDomainColor(row.domain) }">{{ row.app_name.charAt(0) }}</span>
            <div class="card-app-info">
              <span class="card-app-name">{{ row.app_name }}</span>
              <span class="card-bundle">{{ row.bundle_name }}</span>
            </div>
          </div>
          <span class="domain-badge" :style="{ background: getDomainColor(row.domain) + '14', color: getDomainColor(row.domain), borderColor: getDomainColor(row.domain) + '30' }">{{ row.domain }}</span>
        </div>
        <div class="card-body">
          <div class="card-section">
            <span class="card-label">原始内容</span>
            <p class="card-content">{{ row.original_content }}</p>
          </div>
          <div class="card-section">
            <span class="card-label">测试步骤</span>
            <p class="card-content card-steps">{{ row.test_steps }}</p>
          </div>
          <div v-if="getCaseHistory(row)" class="card-section card-exec-history">
            <span class="card-label">执行历史</span>
            <div class="card-history-stats">
              <span class="history-item">
                <span class="history-label">运行</span>
                <span class="history-value">{{ getCaseHistory(row)!.total_runs }}次</span>
              </span>
              <span class="history-item">
                <span class="history-label">通过率</span>
                <span :class="['history-value', getCaseHistory(row)!.pass_rate >= 80 ? 'text-success' : getCaseHistory(row)!.pass_rate >= 50 ? 'text-warning' : 'text-danger']">
                  {{ getCaseHistory(row)!.pass_rate }}%
                </span>
              </span>
              <span class="history-item">
                <span class="history-label">均耗时</span>
                <span class="history-value">{{ formatDuration(getCaseHistory(row)!.avg_duration) }}</span>
              </span>
            </div>
          </div>
          <div v-if="row.annotation" class="card-section card-annotation">
            <span class="card-label">标注</span>
            <div class="card-ann-status">
              <span v-if="row.annotation.human_result === 'PASS'" class="ann-status-icon ann-pass">
                <IconCheck :size="14" />
                <span>PASS</span>
              </span>
              <span v-else class="ann-status-icon ann-fail">
                <IconCircleClose :size="14" />
                <span>FAIL</span>
              </span>
              <span v-if="row.annotation.note" class="ann-note">{{ row.annotation.note }}</span>
            </div>
          </div>
        </div>
        <div class="card-actions">
          <button class="card-action-btn" @click.stop="contextMenu.row = row; executeCase()">
            <svg width="12" height="12" viewBox="0 0 14 14" fill="none"><path d="M3 1.5l9 5.5-9 5.5V1.5z" fill="currentColor"/></svg>
            执行
          </button>
          <button class="card-action-btn" @click.stop="contextMenu.row = row; viewCaseDetail()">
            <svg width="12" height="12" viewBox="0 0 14 14" fill="none"><circle cx="7" cy="7" r="5.5" stroke="currentColor" stroke-width="1.2"/><path d="M7 4.5v3M7 9.5h.01" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>
            详情
          </button>
        </div>
      </div>
    </div>

    <CasesDetailDialog
      v-model="detailVisible"
      :data="detailCase"
      :execution-history="executionHistory"
      :domain-options="domainOptions"
      @annotation-saved="onAnnotationSaved"
      @updated="onDetailUpdated"
    />

    <CasesCreateDialog
      v-model="createVisible"
      :domain-options="domainOptions"
      @created="fetchAll"
    />

    <CasesPlanDialog
      v-model="planDialogVisible"
      :selected-cases="selectedCasesForPlan"
      @added="onPlanAdded"
    />

    <CasesAiImportDialog
      v-model="aiImportVisible"
      :domain-options="domainOptions"
      @imported="fetchAll"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { UiButton, UiCheckbox, UiPagination, Toast, confirm, IconCheck, IconCircleClose } from '@/ui'
import { listCases, listCasesPaginated, listDomains, listApps, createTask, batchDeleteCases, getCasesExecutionHistory } from '@/api'
import type { CaseItem, CaseExecutionHistory, CaseAnnotation } from '@/types'
import { VALID_DOMAINS } from '@/types'
import CasesDetailDialog from '@/components/cases/CasesDetailDialog.vue'
import CasesCreateDialog from '@/components/cases/CasesCreateDialog.vue'
import CasesPlanDialog from '@/components/cases/CasesPlanDialog.vue'
import CasesAiImportDialog from '@/components/cases/CasesAiImportDialog.vue'

const router = useRouter()

const cases = ref<CaseItem[]>([])
const domains = ref<string[]>(VALID_DOMAINS as unknown as string[])
const apps = ref<string[]>([])
const filterDomains = ref<string[]>([])
const filterApps = ref<string[]>([])
const detailVisible = ref(false)
const detailCase = ref<CaseItem | null>(null)
const createVisible = ref(false)
const batchMode = ref(false)
const selectedKeys = ref<string[]>([])
const contextMenu = ref({ visible: false, x: 0, y: 0, row: null as CaseItem | null })
const viewMode = ref<'table' | 'card'>('table')
const domainsExpanded = ref(false)
const appsExpanded = ref(false)
const domainsPillGroup = ref<HTMLElement | null>(null)
const appsPillGroup = ref<HTMLElement | null>(null)
const domainsOverflow = ref(false)
const appsOverflow = ref(false)
const planDialogVisible = ref(false)
const executionHistory = ref<Record<string, CaseExecutionHistory>>({})
const currentPage = ref(1)
const pageSize = 20
const aiImportVisible = ref(false)
const totalCasesCount = ref(0)
const sortBy = ref<'pass_rate' | 'total_runs' | 'avg_duration' | null>(null)
const sortOrder = ref<'asc' | 'desc'>('desc')
const sortDropdownVisible = ref(false)
const sortTriggerRef = ref<HTMLButtonElement | null>(null)
const sortDropdownPos = ref({ top: 0, left: 0 })

function toggleSortDropdown() {
  if (sortDropdownVisible.value) {
    sortDropdownVisible.value = false
    return
  }
  const btn = sortTriggerRef.value
  if (btn) {
    const rect = btn.getBoundingClientRect()
    sortDropdownPos.value = { top: rect.bottom + 4, left: rect.right - 120 }
  }
  sortDropdownVisible.value = true
}

const DOMAIN_COLORS = ['#4f6ef7', '#e85d04', '#2da44e', '#9333ea', '#d4a72c', '#0891b2', '#dc2626', '#7c3aed']

function getDomainColor(domain: string): string {
  if (!domain) return DOMAIN_COLORS[0]
  let hash = 0
  for (let i = 0; i < domain.length; i++) hash = domain.charCodeAt(i) + ((hash << 5) - hash)
  return DOMAIN_COLORS[Math.abs(hash) % DOMAIN_COLORS.length]
}

const executionSummary = computed(() => {
  const history = executionHistory.value
  const entries = Object.entries(history)

  if (entries.length === 0) {
    return {
      avgDuration: '-',
      maxDuration: '-',
      minDuration: '-',
      avgTokens: '-',
      maxTokens: '-',
      minTokens: '-',
    }
  }

  const allDurations = entries.map(([_, h]) => h.avg_duration).filter(d => d > 0)
  const avgDuration = allDurations.length > 0
    ? allDurations.reduce((sum, d) => sum + d, 0) / allDurations.length
    : 0
  const maxDuration = entries.length > 0 ? Math.max(...entries.map(([_, h]) => h.max_duration)) : 0
  const minDuration = entries.length > 0 ? Math.min(...entries.map(([_, h]) => h.min_duration).filter(d => d > 0)) : 0

  const avgTokens = entries.reduce((sum, [_, h]) => sum + h.avg_tokens, 0)
  const maxTokens = Math.max(...entries.map(([_, h]) => h.max_tokens))
  const minTokens = Math.min(...entries.map(([_, h]) => h.avg_tokens).filter(t => t > 0))

  return {
    avgDuration: avgDuration > 0 ? formatDuration(avgDuration) : '-',
    maxDuration: maxDuration > 0 ? formatDuration(maxDuration) : '-',
    minDuration: minDuration > 0 ? formatDuration(minDuration) : '-',
    avgTokens: avgTokens > 0 ? formatTokens(Math.round(avgTokens / entries.length)) : '-',
    maxTokens: maxTokens > 0 ? formatTokens(maxTokens) : '-',
    minTokens: minTokens > 0 && minTokens < Infinity ? formatTokens(minTokens) : '-',
  }
})

const domainOptions = computed(() => domains.value.map(d => ({ label: d, value: d })))
const annotatedCount = computed(() => cases.value.filter(c => c.annotation).length)

function formatTokens(n: number): string {
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K'
  return n.toString()
}

function toggleFilterDomain(d: string) {
  filterDomains.value = filterDomains.value.includes(d)
    ? filterDomains.value.filter(x => x !== d)
    : [...filterDomains.value, d]
}

function toggleFilterApp(a: string) {
  filterApps.value = filterApps.value.includes(a)
    ? filterApps.value.filter(x => x !== a)
    : [...filterApps.value, a]
}

function onRowContextMenu(row: CaseItem, _column: any, event: MouseEvent) {
  event.preventDefault()
  contextMenu.value = { visible: true, x: event.clientX, y: event.clientY, row }
}

function closeContextMenu() {
  contextMenu.value.visible = false
}

function executeCase() {
  const row = contextMenu.value.row
  closeContextMenu()
  if (!row) return
  createTask({ task: row.test_steps, task_name: `${row.app_name} - ${row.original_content}` })
    .then(() => {
      Toast.success('任务已提交')
      router.push({ name: 'tasks' })
    })
    .catch(() => Toast.error('提交任务失败'))
}

function executeSingleCase(row: CaseItem) {
  createTask({ task: row.test_steps, task_name: `${row.app_name} - ${row.original_content}` })
    .then(() => {
      Toast.success('任务已提交')
      router.push({ name: 'tasks' })
    })
    .catch(() => Toast.error('提交任务失败'))
}

async function deleteSingleCase(row: CaseItem) {
  if (!row._source || row._index === undefined) return
  try {
    await confirm(`确定删除用例「${row.original_content}」？`, '删除后不可恢复')
    await batchDeleteCases([{ _source: row._source, _index: row._index }])
    Toast.success('用例已删除')
    selectedKeys.value = selectedKeys.value.filter(k => k !== getRowKey(row))
    await fetchAll()
  } catch (err: any) {
    if (err !== 'cancel') Toast.error(err?.response?.data?.detail || '删除失败')
  }
}

function viewCaseDetail() {
  const row = contextMenu.value.row
  closeContextMenu()
  if (!row) return
  openDetail(row)
}

function annotateCase() {
  const row = contextMenu.value.row
  closeContextMenu()
  if (!row) return
  openDetail(row)
  nextTick(() => {
    const panel = document.querySelector('.detail-dialog .case-annotation-panel')
    if (panel) panel.scrollIntoView({ behavior: 'smooth' })
  })
}

function onAnnotationSaved(annotation: CaseAnnotation) {
  if (detailCase.value) {
    detailCase.value.annotation = annotation
    const idx = cases.value.findIndex(c => c.uuid === detailCase.value!.uuid)
    if (idx >= 0) {
      cases.value[idx].annotation = annotation
    }
  }
}

async function onDetailUpdated() {
  await fetchAll()
  if (detailCase.value) {
    const refreshed = cases.value.find(c => c.uuid === detailCase.value!.uuid)
    if (refreshed) detailCase.value = refreshed
  }
}

function getRowKey(row: CaseItem): string {
  return `${row._source}_${row._index}`
}

function getRowAnnotationClass(row: CaseItem): string {
  if (!row.annotation) return ''
  if (row.annotation.accuracy === 'accurate') return 'row-accurate'
  if (row.annotation.accuracy === 'inaccurate') return 'row-inaccurate'
  return ''
}

const isAllSelected = computed(() => selectedKeys.value.length === filteredCases.value.length && filteredCases.value.length > 0)
const isIndeterminate = computed(() => selectedKeys.value.length > 0 && selectedKeys.value.length < filteredCases.value.length)

function toggleRow(row: CaseItem, checked: boolean) {
  const key = getRowKey(row)
  if (checked) {
    if (!selectedKeys.value.includes(key)) selectedKeys.value.push(key)
  } else {
    selectedKeys.value = selectedKeys.value.filter(k => k !== key)
  }
}

function toggleAll(checked: boolean) {
  if (checked) {
    selectedKeys.value = filteredCases.value.map(getRowKey)
  } else {
    selectedKeys.value = []
  }
}

function selectAllVisible() {
  selectedKeys.value = filteredCases.value.map(getRowKey)
}

function exitBatchMode() {
  batchMode.value = false
  selectedKeys.value = []
}

function onRowClick(row: CaseItem) {
  if (batchMode.value) {
    toggleRow(row, !selectedKeys.value.includes(getRowKey(row)))
  } else {
    openDetail(row)
  }
}

function openDetail(row: CaseItem) {
  detailCase.value = row
  detailVisible.value = true
}

async function handleBatchDelete() {
  if (selectedKeys.value.length === 0) return
  try {
    await confirm(`确定删除 ${selectedKeys.value.length} 个用例？`, '删除后不可恢复')
    const items = selectedKeys.value.map(key => {
      const [source, index] = key.split('_')
      return { _source: source, _index: parseInt(index) }
    })
    await batchDeleteCases(items)
    Toast.success(`已删除 ${selectedKeys.value.length} 个用例`)
    exitBatchMode()
    await fetchAll()
  } catch (err: any) {
    if (err !== 'cancel') Toast.error(err?.response?.data?.detail || '删除失败')
  }
}

const selectedCasesForPlan = computed(() =>
  filteredCases.value.filter(c => selectedKeys.value.includes(getRowKey(c)))
)

function handleBatchExecute() {
  const selected = selectedCasesForPlan.value
  if (selected.length === 0) return
  const casesData = selected.map(c => ({
    uuid: c.uuid, app_name: c.app_name, bundle_name: c.bundle_name,
    original_content: c.original_content, test_steps: c.test_steps, domain: c.domain,
  }))
  const task = selected.map(c => c.test_steps).join('\n')
  const sourceCases = selected.map(c => c.uuid).filter((u): u is string => !!u)
  createTask({
    task,
    task_name: `批量执行: ${selected.length}个用例`,
    cases: casesData,
    source_cases: sourceCases,
  })
    .then(() => {
      Toast.success('任务已提交')
      exitBatchMode()
      router.push({ name: 'tasks' })
    })
    .catch(() => Toast.error('提交任务失败'))
}

function onPlanAdded() {
  exitBatchMode()
}

const hasFilter = computed(() => filterDomains.value.length > 0 || filterApps.value.length > 0)

const sortTooltip = computed(() => {
  if (!sortBy.value) return '点击排序'
  const fieldNames: Record<string, string> = { pass_rate: '通过率', total_runs: '运行次数', avg_duration: '平均耗时' }
  const orderName = sortOrder.value === 'desc' ? '降序' : '升序'
  return `${fieldNames[sortBy.value]} ${orderName}，点击切换`
})

function cycleSortOrder() {
  if (!sortBy.value) {
    sortBy.value = 'pass_rate'
    sortOrder.value = 'desc'
  } else if (sortOrder.value === 'desc') {
    sortOrder.value = 'asc'
  } else {
    sortBy.value = null
    sortOrder.value = 'desc'
  }
  currentPage.value = 1
  sortDropdownVisible.value = false
}

function setSortBy(field: 'pass_rate' | 'total_runs' | 'avg_duration') {
  if (sortBy.value === field) {
    sortOrder.value = sortOrder.value === 'desc' ? 'asc' : 'desc'
  } else {
    sortBy.value = field
    sortOrder.value = 'desc'
  }
  currentPage.value = 1
  sortDropdownVisible.value = false
}

function clearSort() {
  sortBy.value = null
  sortOrder.value = 'desc'
  currentPage.value = 1
  sortDropdownVisible.value = false
}

const filteredCases = computed(() => {
  return cases.value.filter(c => {
    if (filterDomains.value.length && !filterDomains.value.includes(c.domain)) return false
    if (filterApps.value.length && !filterApps.value.includes(c.app_name)) return false
    return true
  })
})

const paginatedCases = computed(() => filteredCases.value)

watch([filterDomains, filterApps], () => { currentPage.value = 1 })
watch([sortBy, sortOrder], () => { fetchCases() })

const loading = ref(false)

async function fetchCases() {
  try {
    const params: Parameters<typeof listCasesPaginated>[0] = {
      page: currentPage.value,
      page_size: pageSize,
    }
    if (sortBy.value) {
      params.sort_by = sortBy.value
      params.sort_order = sortOrder.value
    }
    const result = await listCasesPaginated(params)
    cases.value = result.items
    totalCasesCount.value = result.total
  } catch (err) {
    console.error('加载用例失败:', err)
    Toast.error('加载用例失败')
  }
}

async function fetchAll() {
  loading.value = true
  try {
    await fetchCases()
    const serverDomains = await listDomains()
    domains.value = serverDomains
    apps.value = await listApps()
    executionHistory.value = await getCasesExecutionHistory()
    await nextTick()
    checkFilterOverflow()
  } catch (err) {
    console.error('加载用例失败:', err)
    Toast.error('加载用例失败')
  } finally {
    loading.value = false
  }
}

watch(currentPage, () => { fetchCases() })

function checkFilterOverflow() {
  if (domainsPillGroup.value) {
    domainsOverflow.value = domainsPillGroup.value.scrollHeight > domainsPillGroup.value.clientHeight
  }
  if (appsPillGroup.value) {
    appsOverflow.value = appsPillGroup.value.scrollHeight > appsPillGroup.value.clientHeight
  }
}

function getCaseHistory(row: CaseItem): CaseExecutionHistory | null {
  return executionHistory.value[row.test_steps] || null
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`
  const m = Math.floor(seconds / 60)
  const s = Math.round(seconds % 60)
  return s > 0 ? `${m}m${s}s` : `${m}m`
}

function closeSortDropdown() {
  sortDropdownVisible.value = false
}

onMounted(() => {
  fetchAll()
  document.addEventListener('click', closeContextMenu)
  document.addEventListener('click', closeSortDropdown)
})

onUnmounted(() => {
  document.removeEventListener('click', closeContextMenu)
  document.removeEventListener('click', closeSortDropdown)
})
</script>

<style>
.cases-page {
  padding: 28px 32px;
  min-height: 100%;
}
@keyframes fadeInPage {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}

.cases-page .page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 24px;
}
.cases-page .header-left {
  display: flex;
  align-items: baseline;
  gap: 12px;
}
.cases-page .header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.cases-page .page-title {
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.5px;
}
.cases-page .cases-count {
  font-size: 14px;
  color: var(--text-muted);
  background: var(--hover-bg);
  padding: 3px 10px;
  border-radius: 20px;
}
.cases-page .create-btn {
  font-weight: 600;
  display: flex;
  align-items: center;
}

.view-toggle {
  display: flex;
  background: var(--hover-bg);
  border-radius: 8px;
  padding: 2px;
  gap: 2px;
}
.toggle-btn {
  width: 32px;
  height: 28px;
  border: none;
  background: transparent;
  border-radius: 6px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  transition: all 0.15s ease;
}
.toggle-btn:hover {
  color: var(--text-primary);
}
.toggle-btn.active {
  background: var(--card-bg);
  color: var(--accent);
  box-shadow: 0 1px 3px rgba(0,0,0,0.08);
}

.filter-area {
  visibility: hidden;
  opacity: 0;
  transition: opacity 0.25s ease;
}
.filter-area.loaded {
  visibility: visible;
  opacity: 1;
}

.cases-page .stats-row {
  display: flex;
  gap: 12px;
  margin-bottom: 20px;
}
.cases-page .stat-card {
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
.cases-page .stat-card:hover {
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.06);
  transform: translateY(-1px);
}
.cases-page .stat-card-multi {
  flex: 1.5;
}
.cases-page .stat-info-multi {
  display: flex;
  gap: 16px;
}
.cases-page .stat-row {
  display: flex;
  flex-direction: column;
  align-items: center;
}
.cases-page .stat-row-value {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
}
.cases-page .stat-row-label {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}
.cases-page .stat-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  flex-shrink: 0;
}
.cases-page .icon-total {
  background: rgba(79, 110, 247, 0.1);
  color: var(--accent);
}
.cases-page .icon-duration {
  background: rgba(139, 92, 246, 0.1);
  color: #8b5cf6;
}
.cases-page .icon-token {
  background: rgba(16, 185, 129, 0.1);
  color: #10b981;
}
.cases-page .stat-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.cases-page .stat-value {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
}
.cases-page .stat-label {
  font-size: 13px;
  color: var(--text-muted);
}

.cases-page .filter-bar {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 20px;
  padding: 14px 18px;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  min-height: 110px;
}
.filter-section {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  min-width: 0;
}
.filter-section > .filter-label {
  padding-top: 6px;
}
.cases-page .filter-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
  white-space: nowrap;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  flex-shrink: 0;
}
.pill-wrap {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  flex: 1;
  min-width: 0;
}
.pill-group {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  flex: 1;
  min-width: 0;
  max-height: 32px;
  overflow: hidden;
}
.pill-group.expanded {
  max-height: none;
}
.pill-toggle {
  width: 28px;
  height: 28px;
  border: 1px solid var(--border-subtle);
  border-radius: 50%;
  background: transparent;
  color: var(--text-muted);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.15s ease;
  flex-shrink: 0;
}
.pill-toggle:hover {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-soft);
}
.pill-toggle svg {
  transition: transform 0.2s ease;
}
.pill-toggle svg.rotated {
  transform: rotate(180deg);
}
.pill {
  padding: 4px 14px;
  border-radius: 20px;
  border: 1px solid var(--border-subtle);
  background: transparent;
  color: var(--text-muted);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
  white-space: nowrap;
  flex-shrink: 0;
}
.pill:hover {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-soft);
}
.pill.active {
  background: var(--accent);
  color: #fff;
  border-color: var(--accent);
}

.cases-page .table-area {
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  overflow: hidden;
  max-width: 100%;
}

.cases-table {
  width: 100%;
  table-layout: auto;
  min-width: 700px;
}
.cases-table .col-select { width: 40px; }
.cases-table .col-app { width: 100px; }
.cases-table .col-bundle { width: 150px; }
.cases-table .col-domain { width: 80px; }
.cases-table .col-steps { width: auto; }
.cases-table .col-history { width: 180px; }
.cases-table .col-actions { width: 1%; white-space: nowrap; }
.cases-table .selection-col {
  width: 40px;
  min-width: 40px;
  max-width: 40px;
  text-align: center;
  padding: 0;
  vertical-align: middle;
}
.cases-table .selection-col > div {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 36px;
}
.cases-table:not(.batch-mode) .selection-col .ui-checkbox {
  opacity: 0;
  pointer-events: none;
}
.cases-table thead th {
  background: var(--bg);
  color: var(--text-muted);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.5px;
  text-transform: uppercase;
  border-bottom: 1px solid var(--border-subtle);
  padding: 10px 12px;
  text-align: left;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cases-table tbody tr {
  transition: background 0.15s;
  cursor: pointer;
}
.cases-table tbody tr:hover {
  background: var(--hover-bg);
}
.cases-table tbody td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--border-subtle);
  vertical-align: middle;
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cases-table .col-steps-wrap {
  white-space: normal;
  word-break: break-word;
}

.app-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}
.cases-page .bundle-text {
  font-size: 13px;
  color: var(--text-muted);
  display: block;
  line-height: 36px;
}
.domain-badge {
  display: inline-flex;
  align-items: center;
  vertical-align: middle;
  padding: 0 10px;
  border-radius: 20px;
  font-size: 12px;
  font-weight: 600;
  border: 1px solid;
  white-space: nowrap;
  height: 28px;
  line-height: 28px;
}
.cases-page .steps-text {
  font-size: 14px;
  color: var(--text-muted);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  line-height: 1.5;
}

.card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 14px;
}
.case-card {
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  padding: 18px;
  transition: box-shadow 0.2s, transform 0.2s, border-color 0.2s;
  cursor: context-menu;
}
.case-card:hover {
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.07);
  transform: translateY(-2px);
}
.case-card.selected {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}
.card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}
.card-app-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.card-avatar {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 15px;
  flex-shrink: 0;
}
.card-app-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.card-app-name {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
}
.card-bundle {
  font-size: 12px;
  color: var(--text-muted);
}
.card-body {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 14px;
}
.card-section {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.card-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}
.card-content {
  font-size: 14px;
  color: var(--text-primary);
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  margin: 0;
}
.card-steps {
  color: var(--text-muted);
  -webkit-line-clamp: 3;
}
.card-actions {
  display: flex;
  gap: 8px;
  padding-top: 12px;
  border-top: 1px solid var(--border-subtle);
}
.card-action-btn {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 14px;
  border: 1px solid var(--border-subtle);
  background: transparent;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.15s ease;
}
.card-action-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-soft);
}

.cases-page .empty-state {
  padding: 80px 32px;
  text-align: center;
}
.cases-page .empty-icon {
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
.cases-page .empty-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 6px;
}
.cases-page .empty-desc {
  font-size: 14px;
  color: var(--text-muted);
  margin-bottom: 20px;
}
.empty-create-btn {
  font-weight: 600;
}

.cases-page .float-bar {
  position: fixed;
  top: 16px;
  left: calc(16% + (100% - 16%) * 0.5);
  transform: translateX(-50%);
  z-index: 100;
  animation: slideDown 0.2s ease;
}
.cases-page .float-bar-inner {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 12px 20px;
  background: var(--card-bg);
  border: 1px solid var(--accent);
  border-radius: 10px;
  box-shadow: 0 4px 16px rgba(0,0,0,0.1);
  white-space: nowrap;
}
.cases-page .float-bar-count {
  font-size: 15px;
  color: var(--text-primary);
  white-space: nowrap;
}
.cases-page .float-bar-count strong {
  color: var(--accent);
  font-weight: 700;
}
@keyframes slideDown {
  from { opacity: 0; translate: 0 -8px; }
  to { opacity: 1; translate: 0 0; }
}

.cases-page .context-menu {
  position: fixed;
  z-index: 200;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  box-shadow: 0 8px 24px rgba(0,0,0,0.12);
  padding: 5px;
  min-width: 150px;
}
.context-menu-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 14px;
  font-size: 14px;
  color: var(--text-primary);
  cursor: pointer;
  border-radius: 6px;
  transition: background 0.12s;
}
.context-menu-item:hover {
  background: var(--hover-bg);
  color: var(--accent);
}

.exec-stats-cell {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 36px;
}
.exec-stat-item {
  display: flex;
  align-items: center;
  gap: 2px;
}
.exec-stat-label {
  font-size: 11px;
  color: var(--text-muted);
}
.exec-stat-value {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}
.exec-none {
  color: var(--text-muted);
  opacity: 0.5;
  display: block;
  line-height: 36px;
}

.action-cell {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 36px;
  flex-wrap: nowrap;
}
.action-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
  border: 1px solid var(--border-subtle);
  background: transparent;
  color: var(--text-muted);
  white-space: nowrap;
  flex-shrink: 0;
}
.action-btn:hover {
  border-color: var(--text-muted);
  color: var(--text-primary);
}
.action-btn-exec:hover {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-soft);
}
.action-btn-delete:hover {
  border-color: var(--danger);
  color: var(--danger);
  background: rgba(207, 34, 46, 0.06);
}

.card-exec-history {
  padding-top: 8px;
  border-top: 1px solid var(--border-subtle);
}
.card-history-stats {
  display: flex;
  gap: 16px;
  margin-top: 4px;
}
.history-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.history-label {
  font-size: 11px;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.3px;
}
.history-value {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}
.text-success { color: var(--success); }
.text-warning { color: var(--warning); }
.text-danger { color: var(--danger); }

.ann-status-icon {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 13px;
  font-weight: 600;
}
.ann-status-icon.ann-pass {
  color: var(--success);
}
.ann-status-icon.ann-fail {
  color: var(--danger);
}
.ann-note {
  font-size: 12px;
  color: var(--text-muted);
  margin-left: 8px;
}

.icon-annotated {
  color: var(--accent);
}
.stat-total {
  font-size: 14px;
  color: var(--text-muted);
  font-weight: 400;
}

.card-annotation {
  margin-top: 8px;
}
.card-ann-status {
  display: flex;
  align-items: center;
  gap: 6px;
}

.cases-table tbody tr.row-accurate {
  background: rgba(45, 164, 78, 0.06);
}
.cases-table tbody tr.row-accurate:hover {
  background: rgba(45, 164, 78, 0.10);
}
.cases-table tbody tr.row-inaccurate {
  background: rgba(207, 34, 46, 0.06);
}
.cases-table tbody tr.row-inaccurate:hover {
  background: rgba(207, 34, 46, 0.10);
}

.sortable-header {
  position: relative;
}
.sort-header-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
}
.sort-controls {
  display: flex;
  align-items: center;
  gap: 2px;
}
.sort-indicator {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border: none;
  background: transparent;
  border-radius: 4px;
  cursor: pointer;
  color: var(--text-muted);
  transition: all 0.15s ease;
}
.sort-indicator:hover {
  background: var(--hover-bg);
  color: var(--accent);
}
.sort-indicator.active {
  color: var(--accent);
}
.sort-dropdown {
  position: relative;
}
.sort-dropdown-trigger {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 20px;
  border: none;
  background: transparent;
  border-radius: 4px;
  cursor: pointer;
  color: var(--text-muted);
  transition: all 0.15s ease;
}
.sort-dropdown-trigger:hover {
  background: var(--hover-bg);
  color: var(--accent);
}
.sort-dropdown-menu {
  z-index: 1000;
  min-width: 100px;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.1);
  padding: 4px;
  margin-top: 4px;
}
.sort-dropdown-item {
  padding: 8px 12px;
  font-size: 13px;
  color: var(--text-primary);
  cursor: pointer;
  border-radius: 4px;
  transition: background 0.12s;
  white-space: nowrap;
}
.sort-dropdown-item:hover {
  background: var(--hover-bg);
  color: var(--accent);
}
.sort-dropdown-item.active {
  color: var(--accent);
  font-weight: 600;
}
.sort-dropdown-divider {
  height: 1px;
  background: var(--border-subtle);
  margin: 4px 0;
}
</style>
