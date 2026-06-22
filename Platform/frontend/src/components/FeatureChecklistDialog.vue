<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { getFeatureChecklist } from '../api'
import { ElDialog, ElMessage } from 'element-plus'

const props = defineProps<{ modelValue: boolean; taskId: string }>()
const emit = defineEmits<{ (e: 'update:modelValue', val: boolean): void }>()

const loading = ref(false)
const errorMsg = ref('')
const allRows = ref<string[][]>([])
const statsInfo = ref<{ total: number; distribution: string[] }>({ total: 0, distribution: [] })
const treeInfo = ref<string>('')

const searchQuery = ref('')
const currentPage = ref(1)
const pageSize = ref(20)

const filteredRows = computed(() => {
  const q = searchQuery.value.toLowerCase()
  if (!q) return allRows.value
  return allRows.value.filter(row =>
    row.some(cell => cell.toLowerCase().includes(q))
  )
})

const totalFiltered = computed(() => filteredRows.value.length)
const totalPages = computed(() => Math.ceil(totalFiltered.value / pageSize.value))

const paginatedRows = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  return filteredRows.value.slice(start, start + pageSize.value)
})

watch(searchQuery, () => { currentPage.value = 1 })

watch(() => props.modelValue, async (visible) => {
  if (visible && props.taskId) {
    loading.value = true
    errorMsg.value = ''
    allRows.value = []
    statsInfo.value = { total: 0, distribution: [] }
    treeInfo.value = ''
    currentPage.value = 1
    searchQuery.value = ''
    try {
      const res = await getFeatureChecklist(props.taskId)
      const md = typeof res.data === 'string' ? res.data : JSON.stringify(res.data)
      parseMarkdownContent(md)
    } catch (e: any) {
      if (e.response?.status === 404) {
        errorMsg.value = '功能清单文件尚未生成，请等待"功能清单 & 意图推导"节点执行完成。'
      } else {
        errorMsg.value = '获取功能清单失败'
      }
    } finally {
      loading.value = false
    }
  }
})

function parseMarkdownContent(md: string) {
  const lines = md.split('\n')
  let inTable = false
  let rows: string[][] = []

  for (const line of lines) {
    const trimmed = line.trim()
    if (trimmed.startsWith('|') && trimmed.endsWith('|')) {
      const rawCells = line.split('|')
      const cells = rawCells.slice(1, rawCells.length - 1).map(c => c.trim())
      if (cells.every(c => c.match(/^[-:]+$/))) continue
      if (!inTable) {
        inTable = true
        continue
      }
      rows.push(cells)
    } else if (inTable && trimmed === '') {
      inTable = false
    } else if (trimmed.startsWith('## 统计')) {
      const statsLines = []
      const idx = lines.indexOf(line)
      for (let i = idx + 1; i < lines.length; i++) {
        const sl = lines[i].trim()
        if (sl.startsWith('##') || sl === '') break
        if (sl.startsWith('-')) statsLines.push(sl.replace(/^-\s*/, ''))
      }
      statsInfo.value.distribution = statsLines
      const totalMatch = statsLines.find(s => s.includes('功能点总数'))
      if (totalMatch) {
        const num = totalMatch.match(/(\d+)/)
        if (num) statsInfo.value.total = parseInt(num[1])
      }
    } else if (trimmed.startsWith('## 依赖图')) {
      const idx = lines.indexOf(line)
      let treeBlock = ''
      for (let i = idx + 1; i < lines.length; i++) {
        const tl = lines[i]
        if (tl.trim().startsWith('##') && !tl.trim().startsWith('## 依赖图')) break
        treeBlock += tl + '\n'
      }
      treeInfo.value = treeBlock.trim()
    }
  }

  allRows.value = rows
  if (statsInfo.value.total === 0) {
    statsInfo.value.total = rows.length
  }
}

function getPriorityClass(p: string | undefined): string {
  if (!p) return 'priority-default'
  const v = p.toUpperCase()
  if (v === 'P0') return 'priority-critical'
  if (v === 'P1') return 'priority-high'
  if (v === 'P2') return 'priority-medium'
  if (v === 'P3') return 'priority-low'
  return 'priority-default'
}

function getDomainFromPath(path: string): string {
  const parts = path.split(' > ')
  return parts[0] || ''
}

function getDomainColor(domain: string): string {
  const colors: Record<string, string> = {
    '查询中心': '#4f6eff',
    '聚焦': '#06b6d4',
    '课程表': '#8b5cf6',
    '选项': '#f97316',
  }
  for (const [key, color] of Object.entries(colors)) {
    if (domain.includes(key)) return color
  }
  return '#6b7285'
}
</script>

<template>
  <ElDialog
    :model-value="modelValue"
    @update:model-value="emit('update:modelValue', $event)"
    title="功能清单"
    width="85%"
    top="4vh"
    :close-on-click-modal="true"
    class="feature-checklist-dialog"
  >
    <div v-if="loading" class="flex items-center justify-center py-12">
      <div class="loading-spinner"></div>
      <span class="ml-3 text-[var(--text-muted)]">加载中...</span>
    </div>

    <div v-else-if="errorMsg" class="empty-state">
      <div class="empty-icon">📋</div>
      <p class="text-[var(--text-secondary)]">{{ errorMsg }}</p>
    </div>

    <div v-else-if="allRows.length > 0" class="checklist-content">
      <div class="stats-bar">
        <div class="stats-grid">
          <div class="stat-card stat-total">
            <div class="stat-number">{{ statsInfo.total }}</div>
            <div class="stat-label">功能点总数</div>
          </div>
          <div v-for="d in statsInfo.distribution.filter(s => s.includes('='))" :key="d" class="stat-card">
            <div class="stat-number">{{ d.split('=')[1]?.trim() }}</div>
            <div class="stat-label">{{ d.split('=')[0]?.replace('优先级分布', '优先级').trim() }}</div>
          </div>
        </div>
      </div>

      <div class="toolbar">
        <input
          v-model="searchQuery"
          type="text"
          placeholder="搜索 ID、功能名、层级路径、源码位置..."
          class="search-input"
        />
        <div class="page-info">
          共 {{ totalFiltered }} 条，第 {{ currentPage }}/{{ totalPages }} 页
        </div>
      </div>

      <div class="table-wrapper">
        <table class="feature-table">
          <thead>
            <tr>
              <th class="col-id">ID</th>
              <th class="col-name">功能名</th>
              <th class="col-path">层级路径</th>
              <th class="col-source">源码位置</th>
              <th class="col-identifier">控件标识符</th>
              <th class="col-interaction">交互类型</th>
              <th class="col-priority">优先级</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in paginatedRows" :key="row[0]">
              <td class="col-id"><span class="id-tag">{{ row[0] }}</span></td>
              <td class="col-name">{{ row[1] }}</td>
              <td class="col-path">
                <span
                  class="domain-dot"
                  :style="{ backgroundColor: getDomainColor(getDomainFromPath(row[2])) }"
                ></span>
                {{ row[2] }}
              </td>
              <td class="col-source font-mono">{{ row[3] }}</td>
              <td class="col-identifier font-mono">{{ row[4] }}</td>
              <td class="col-interaction">{{ row[5] }}</td>
              <td class="col-priority">
                <span :class="['priority-badge', getPriorityClass(row[6])]">{{ row[6] }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="totalPages > 1" class="pagination">
        <button
          class="page-btn"
          :disabled="currentPage <= 1"
          @click="currentPage--"
        >上一页</button>
        <template v-for="p in totalPages" :key="p">
          <button
            v-if="p === 1 || p === totalPages || Math.abs(p - currentPage) <= 2"
            :class="['page-btn', { active: p === currentPage }]"
            @click="currentPage = p"
          >{{ p }}</button>
          <span v-else-if="Math.abs(p - currentPage) === 3" class="page-ellipsis">...</span>
        </template>
        <button
          class="page-btn"
          :disabled="currentPage >= totalPages"
          @click="currentPage++"
        >下一页</button>
      </div>

      <div v-if="treeInfo" class="tree-section">
        <div class="tree-header">依赖图</div>
        <pre class="tree-content">{{ treeInfo }}</pre>
      </div>
    </div>

    <div v-else class="empty-state">
      <div class="empty-icon">📋</div>
      <p class="text-[var(--text-secondary)]">暂无功能清单数据</p>
    </div>
  </ElDialog>
</template>

<style scoped>
.feature-checklist-dialog :deep(.el-dialog__body) {
  max-height: 80vh;
  overflow-y: auto;
  padding: 16px 20px;
}

.loading-spinner {
  width: 24px;
  height: 24px;
  border: 2px solid var(--border-subtle);
  border-top-color: var(--accent-blue);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 48px 0;
}

.empty-icon {
  font-size: 48px;
  margin-bottom: 12px;
  opacity: 0.5;
}

.stats-bar {
  margin-bottom: 16px;
}

.stats-grid {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.stat-card {
  padding: 10px 16px;
  border-radius: var(--radius-sm);
  text-align: center;
  background: var(--bg-page);
}

.stat-total {
  background: rgba(79, 110, 255, 0.06);
}

.stat-total .stat-number {
  color: var(--accent-blue);
}

.stat-number {
  font-size: 18px;
  font-weight: 700;
  line-height: 1.2;
}

.stat-label {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.search-input {
  flex: 1;
  padding: 8px 14px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  font-size: 13px;
  color: var(--text-primary);
  background: var(--bg-page);
  outline: none;
  transition: border-color 0.2s;
}

.search-input:focus {
  border-color: var(--accent-blue);
}

.search-input::placeholder {
  color: var(--text-muted);
}

.page-info {
  font-size: 12px;
  color: var(--text-muted);
  white-space: nowrap;
}

.table-wrapper {
  overflow-x: auto;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
}

.feature-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.feature-table th {
  padding: 10px 12px;
  text-align: left;
  font-weight: 600;
  font-size: 12px;
  color: var(--text-secondary);
  background: var(--bg-page);
  border-bottom: 2px solid var(--border-subtle);
  white-space: nowrap;
  position: sticky;
  top: 0;
  z-index: 1;
}

.feature-table td {
  padding: 8px 12px;
  border-bottom: 1px solid var(--border-subtle);
  color: var(--text-secondary);
  line-height: 1.5;
  max-width: 300px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.feature-table tr:hover td {
  background: rgba(79, 110, 255, 0.04);
}

.col-id { width: 70px; }
.col-name { min-width: 120px; max-width: 200px; }
.col-path { min-width: 200px; max-width: 350px; }
.col-source { min-width: 200px; max-width: 280px; }
.col-identifier { min-width: 150px; max-width: 250px; }
.col-interaction { width: 80px; }
.col-priority { width: 70px; }

.id-tag {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  font-weight: 600;
  color: var(--accent-blue);
  background: rgba(79, 110, 255, 0.08);
  padding: 2px 6px;
  border-radius: 3px;
}

.domain-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  margin-right: 6px;
  vertical-align: middle;
}

.priority-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 3px;
}

.priority-critical {
  color: #dc2626;
  background: rgba(220, 38, 38, 0.1);
}

.priority-high {
  color: var(--accent-red);
  background: rgba(239, 68, 68, 0.08);
}

.priority-medium {
  color: var(--accent-orange);
  background: rgba(249, 115, 22, 0.08);
}

.priority-low {
  color: var(--accent-green);
  background: rgba(52, 199, 89, 0.08);
}

.priority-default {
  color: var(--text-muted);
  background: rgba(160, 166, 180, 0.08);
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 12px 0;
  margin-top: 8px;
}

.page-btn {
  padding: 4px 12px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  font-size: 12px;
  color: var(--text-secondary);
  background: var(--bg-card);
  cursor: pointer;
  transition: all 0.15s;
}

.page-btn:hover:not(:disabled) {
  border-color: var(--accent-blue);
  color: var(--accent-blue);
}

.page-btn.active {
  background: var(--accent-blue);
  color: #fff;
  border-color: var(--accent-blue);
}

.page-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.page-ellipsis {
  font-size: 12px;
  color: var(--text-muted);
  padding: 0 4px;
}

.tree-section {
  margin-top: 16px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.tree-header {
  padding: 10px 16px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  background: var(--bg-page);
  border-bottom: 1px solid var(--border-subtle);
}

.tree-content {
  padding: 12px 16px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.6;
  margin: 0;
  white-space: pre;
}
</style>
