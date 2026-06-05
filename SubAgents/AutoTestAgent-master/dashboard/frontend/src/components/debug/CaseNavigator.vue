<template>
  <div class="case-navigator">
    <div class="navigator-header">
      <span class="navigator-title">
        用例列表
        <span v-if="cases.length > 0" class="navigator-count">{{ cases.length }} 个</span>
      </span>
    </div>

    <div class="navigator-stats">
      <div class="stat-item stat-pass">
        <span class="stat-num">{{ passCount }}</span>
        <span class="stat-label">通过</span>
      </div>
      <div class="stat-item stat-fail">
        <span class="stat-num">{{ failCount }}</span>
        <span class="stat-label">失败</span>
      </div>
      <div v-if="pendingCount > 0" class="stat-item stat-pending">
        <span class="stat-num">{{ pendingCount }}</span>
        <span class="stat-label">待执行</span>
      </div>
    </div>

    <div class="navigator-list">
      <div
        v-for="caseItem in cases"
        :key="caseItem.exec_index"
        :class="['navigator-item', { 'is-active': caseItem.exec_index === currentIndex }]"
        @click="$emit('selectCase', caseItem.exec_index)"
      >
        <span :class="['item-status-dot', statusClass(caseItem.status)]"></span>
        <span class="item-index">{{ String(caseItem.exec_index).padStart(3, '0') }}</span>
        <span class="item-name" :title="caseItem.case_name">{{ caseItem.case_name }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { BatchCaseResult } from '@/types'

const props = defineProps<{
  cases: BatchCaseResult[]
  currentIndex: number
}>()

defineEmits<{
  selectCase: [execIndex: number]
}>()

const passCount = computed(() => props.cases.filter(c => c.status === 'PASS').length)
const failCount = computed(() => props.cases.filter(c => c.status === 'FAIL').length)
const pendingCount = computed(() => props.cases.filter(c => c.status === 'pending' || c.status === 'running' || c.status === 'UNKNOWN').length)

function statusClass(status: string): string {
  if (status === 'PASS') return 'status-pass'
  if (status === 'FAIL') return 'status-fail'
  if (status === 'running') return 'status-running'
  return 'status-pending'
}
</script>

<style scoped>
.case-navigator {
  width: 280px;
  background: var(--card-bg);
  border-right: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  height: 100%;
}

.navigator-header {
  display: flex;
  align-items: center;
  padding: 14px 16px;
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
}

.navigator-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
  display: flex;
  align-items: center;
  gap: 8px;
}

.navigator-count {
  font-size: 11px;
  color: var(--text-muted);
  background: var(--bg);
  padding: 2px 8px;
  border-radius: 10px;
  font-weight: 500;
}

.navigator-stats {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
}

.stat-item {
  display: flex;
  align-items: center;
  gap: 4px;
}

.stat-num {
  font-size: 14px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.stat-label {
  font-size: 11px;
  color: var(--text-muted);
  font-weight: 500;
}

.stat-pass .stat-num { color: var(--success); }
.stat-fail .stat-num { color: var(--danger); }
.stat-pending .stat-num { color: var(--text-muted); }

.navigator-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px 0;
}

.navigator-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 16px;
  cursor: pointer;
  transition: all 0.15s ease;
  border-left: 3px solid transparent;
}

.navigator-item:hover {
  background: var(--hover-bg);
}

.navigator-item.is-active {
  background: var(--accent-soft);
  border-left-color: var(--accent);
}

.item-status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.status-pass {
  background: var(--success);
  box-shadow: 0 0 4px var(--success);
}

.status-fail {
  background: var(--danger);
  box-shadow: 0 0 4px var(--danger);
}

.status-running {
  background: var(--accent);
  animation: pulse 1.5s ease-in-out infinite;
}

.status-pending {
  background: var(--border-subtle);
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

.item-index {
  font-size: 11px;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-weight: 500;
  flex-shrink: 0;
}

.item-name {
  font-size: 13px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}

.navigator-item:hover .item-name {
  color: var(--text-primary);
}

.navigator-item.is-active .item-name {
  color: var(--accent);
  font-weight: 500;
}

.navigator-item.is-active .item-index {
  color: var(--accent);
}

.navigator-list::-webkit-scrollbar {
  width: 4px;
}

.navigator-list::-webkit-scrollbar-track {
  background: transparent;
}

.navigator-list::-webkit-scrollbar-thumb {
  background: var(--border-subtle);
  border-radius: 2px;
}

.navigator-list::-webkit-scrollbar-thumb:hover {
  background: var(--text-muted);
}
</style>
