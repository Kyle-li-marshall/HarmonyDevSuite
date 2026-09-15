<template>
  <div class="home-page">
    <div class="hero-section">
      <div class="hero-badge">AutoTest Agent</div>
      <h1 class="hero-title">HarmonyOS 自动化测试平台</h1>
      <p class="hero-desc">通过自然语言指令，驱动 AI Agent 自动执行设备测试操作</p>
    </div>

    <div class="stats-row">
      <div class="stat-card">
        <div class="stat-icon icon-task">
          <IconDocument :size="18" />
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ taskStats.total }}</span>
          <span class="stat-label">测试任务</span>
        </div>
      </div>
      <div class="stat-card">
        <div class="stat-icon icon-plan">
          <IconList :size="18" />
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ planStats.total }}</span>
          <span class="stat-label">执行计划</span>
        </div>
      </div>
      <div class="stat-card">
        <div class="stat-icon icon-cases">
          <IconFolder :size="18" />
        </div>
        <div class="stat-info">
          <span class="stat-value">{{ caseStats.total }}</span>
          <span class="stat-label">测试用例</span>
        </div>
      </div>
    </div>

    <div class="section-row">
      <div class="section-card">
        <div class="section-header">
          <h3 class="section-title">近期任务</h3>
          <UiButton text size="small" @click="router.push('/tasks')">查看全部</UiButton>
        </div>
        <div v-if="taskStore.recentTasks.length === 0" class="section-empty">暂无任务记录</div>
        <div v-for="task in taskStore.recentTasks" :key="task.task_id" class="section-item" @click="router.push({ name: 'task-detail', params: { id: task.task_id } })">
          <div class="item-left">
            <span :class="['item-dot', `dot-${task.status}`]"></span>
            <span class="item-name" :title="task.task_name || task.task_id">{{ task.task_name || task.task_id }}</span>
          </div>
          <div class="item-right">
            <span class="item-time">{{ formatTime(task.created_at) }}</span>
          </div>
        </div>
      </div>

      <div class="section-card">
        <div class="section-header">
          <h3 class="section-title">近期计划</h3>
          <UiButton text size="small" @click="router.push('/plans')">查看全部</UiButton>
        </div>
        <div v-if="recentPlans.length === 0" class="section-empty">暂无计划记录</div>
        <div v-for="plan in recentPlans" :key="plan.plan_id" class="section-item" @click="router.push({ name: 'plan-detail', params: { id: plan.plan_id } })">
          <div class="item-left">
            <span class="item-dot dot-completed"></span>
            <span class="item-name">{{ plan.category }}</span>
          </div>
          <div class="item-right">
          <span class="item-count">{{ getPlanExecutionInfo(plan) }}</span>
          </div>
        </div>
      </div>
    </div>

    <div class="section-row" v-if="trends?.daily_cases?.length">
      <div class="section-card home-chart-card">
        <div class="section-header">
          <h3 class="section-title">近 7 天用例执行趋势</h3>
          <UiButton text size="small" @click="router.push('/analytics')">详细分析</UiButton>
        </div>
        <div class="mini-chart-wrap">
          <svg :viewBox="`0 0 ${miniW} ${miniH}`" class="mini-chart">
            <polyline v-if="miniPassPts.length > 1" :points="miniPassPts" fill="none" stroke="#2da44e" stroke-width="2" stroke-linejoin="round" />
            <polyline v-if="miniFailPts.length > 1" :points="miniFailPts" fill="none" stroke="#cf222e" stroke-width="2" stroke-linejoin="round" />
            <g v-for="(p, i) in miniPassDots" :key="'mp'+i">
              <circle :cx="p.x" :cy="p.y" r="3" fill="#2da44e" />
              <title>{{ p.date }}: {{ p.val }} 通过</title>
            </g>
            <g v-for="(p, i) in miniFailDots" :key="'mf'+i">
              <circle :cx="p.x" :cy="p.y" r="3" fill="#cf222e" />
              <title>{{ p.date }}: {{ p.val }} 失败</title>
            </g>
            <g v-for="(lbl, i) in miniXLabels" :key="'mx'+i">
              <text :x="lbl.x" :y="miniH - 2" text-anchor="middle" class="mini-label-x">{{ lbl.text }}</text>
            </g>
          </svg>
          <div class="mini-legend">
            <span class="mini-legend-item"><span class="mini-legend-dot" style="background:#2da44e"></span>通过</span>
            <span class="mini-legend-item"><span class="mini-legend-dot" style="background:#cf222e"></span>失败</span>
          </div>
        </div>
      </div>
    </div>

    <div class="quick-actions">
      <UiButton type="primary" size="large" class="action-btn" @click="router.push('/tasks')">
        <IconPlus :size="16" />
        新建任务
      </UiButton>
      <UiButton size="large" class="action-btn" @click="router.push('/plans')">
        <IconList :size="16" />
        执行计划
      </UiButton>
      <UiButton size="large" class="action-btn" @click="router.push('/analytics')">
        <IconChart :size="16" />
        数据分析
      </UiButton>
      <UiButton size="large" class="action-btn" @click="router.push('/config')">
        <IconSetting :size="16" />
        系统配置
      </UiButton>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, defineComponent, h } from 'vue'
import { useRouter } from 'vue-router'
import { IconDocument, IconList, IconPlus, IconSetting, IconFolder, UiButton, Toast } from '@/ui'
import { listBatchPlans, getAnalyticsTrends } from '@/api'
import { useTaskStore } from '@/composables/useTaskStore'
import type { BatchPlan, AnalyticsTrends } from '@/types'

const IconChart = defineComponent({
  name: 'IconChart',
  props: { size: { type: [Number, String], default: 16 } },
  setup(props) {
    return () => h('svg', { width: props.size, height: props.size, viewBox: '0 0 24 24', fill: 'none', innerHTML: '<path d="M4 20h16M4 20V10m4 10V4m4 16v-8m4 8V8m4 12v-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>' })
  }
})

const router = useRouter()
const taskStore = useTaskStore()
const plans = ref<BatchPlan[]>([])
const trends = ref<AnalyticsTrends | null>(null)

const recentPlans = computed(() => plans.value.slice(0, 5))

const taskStats = computed(() => ({
  total: taskStore.tasks.length,
  running: taskStore.runningCount,
  pending: taskStore.pendingCount,
  completed: taskStore.completedCount,
  failed: taskStore.failedCount,
}))

const planStats = computed(() => ({
  total: plans.value.length,
  running: 0,
  completed: 0,
}))

const caseStats = computed(() => {
  const distribution = trends.value?.status_distribution
  return {
    total: (distribution?.PASS ?? 0) + (distribution?.FAIL ?? 0) + (distribution?.UNKNOWN ?? 0),
  }
})

function getPlanExecutionInfo(_plan: BatchPlan): string {
  return '查看'
}

function formatTime(iso: string): string {
  try { return new Date(iso).toLocaleString('zh-CN') } catch { return iso }
}

const miniW = 500
const miniH = 140
const miniPad = 30

const last7Days = computed(() => {
  if (!trends.value) return []
  return trends.value.daily_cases.slice(-7)
})

const miniMax = computed(() => {
  const vals = last7Days.value.map(d => Math.max(d.pass, d.fail))
  return Math.max(...vals, 1)
})

function miniX(i: number, total: number): number {
  if (total <= 1) return miniPad
  return miniPad + (i / (total - 1)) * (miniW - miniPad - 10)
}

function miniY(val: number): number {
  return miniH - 20 - (val / miniMax.value) * (miniH - 36)
}

const miniPassPts = computed(() => last7Days.value.map((d, i) => `${miniX(i, last7Days.value.length)},${miniY(d.pass)}`).join(' '))
const miniFailPts = computed(() => last7Days.value.map((d, i) => `${miniX(i, last7Days.value.length)},${miniY(d.fail)}`).join(' '))

const miniPassDots = computed(() => last7Days.value.map((d, i) => ({ x: miniX(i, last7Days.value.length), y: miniY(d.pass), date: d.date, val: d.pass })))
const miniFailDots = computed(() => last7Days.value.map((d, i) => ({ x: miniX(i, last7Days.value.length), y: miniY(d.fail), date: d.date, val: d.fail })))

const miniXLabels = computed(() => last7Days.value.map((d, i) => ({ x: miniX(i, last7Days.value.length), text: d.date.slice(5) })))

onMounted(async () => {
  try {
    const [, p, tr] = await Promise.all([taskStore.fetchTasks(), listBatchPlans(), getAnalyticsTrends(7)])
    plans.value = p
    trends.value = tr
  } catch (err) {
    console.error('加载首页数据失败:', err)
    Toast.error('加载首页数据失败')
  }
})
</script>

<style>
.home-page {
  padding: 28px 32px;
  display: flex;
  flex-direction: column;
  height: 100%;
  box-sizing: border-box;
}
.hero-section {
  margin-bottom: 28px;
}
.hero-badge {
  display: inline-block;
  padding: 4px 12px;
  border-radius: 6px;
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.5px;
  margin-bottom: 12px;
}
.hero-title {
  font-size: 28px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.5px;
  margin-bottom: 8px;
}
.hero-desc {
  font-size: 16px;
  color: var(--text-muted);
  max-width: 540px;
}

.stats-row {
  display: flex;
  gap: 12px;
  margin-bottom: 24px;
}
.stat-card {
  flex: 1;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 18px;
  display: flex;
  align-items: center;
  gap: 14px;
  transition: box-shadow 0.2s;
}
.stat-card:hover {
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.06);
}
.stat-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
}
.icon-task { background: rgba(79, 110, 247, 0.1); color: var(--accent); }
.icon-plan { background: rgba(210, 168, 44, 0.1); color: var(--warning); }
.icon-cases { background: rgba(139, 92, 246, 0.1); color: #8b5cf6; }
.stat-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.stat-value {
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
}
.stat-label {
  font-size: 13px;
  color: var(--text-muted);
}

.section-row {
  display: flex;
  gap: 16px;
  margin-bottom: 28px;
  flex: 1;
  min-height: 0;
}
.section-card {
  flex: 1;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 20px;
  display: flex;
  flex-direction: column;
  overflow-y: auto;
  min-height: 0;
}
.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
  flex-shrink: 0;
}
.section-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-primary);
}
.section-empty {
  color: var(--text-muted);
  font-size: 14px;
  padding: 12px 0;
}
.section-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 0;
  border-bottom: 1px solid var(--border-subtle);
  cursor: pointer;
  transition: background 0.15s;
}
.section-item:last-child {
  border-bottom: none;
}
.section-item:hover {
  background: var(--hover-bg);
  margin: 0 -20px;
  padding: 10px 20px;
}
.item-left {
  display: flex;
  align-items: center;
  gap: 8px;
}
.item-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
}
.dot-running { background: var(--accent); }
.dot-pending { background: var(--warning); }
.dot-completed { background: var(--success); }
.dot-failed { background: var(--danger); }
.item-name {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 200px;
}
.item-right {
  display: flex;
  align-items: center;
  gap: 8px;
}
.item-time {
  font-size: 13px;
  color: var(--text-muted);
}
.item-count {
  font-size: 13px;
  color: var(--text-muted);
}

.home-chart-card {
  flex: 1;
}
.mini-chart-wrap {
  padding: 8px 0;
}
.mini-chart {
  width: 100%;
  max-width: 500px;
  height: auto;
  display: block;
  margin: 0 auto;
}
.mini-label-x {
  font-size: 8px;
  fill: var(--text-muted);
}
.mini-legend {
  display: flex;
  gap: 16px;
  justify-content: center;
  margin-top: 6px;
}
.mini-legend-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--text-muted);
}
.mini-legend-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.quick-actions {
  display: flex;
  gap: 12px;
  margin-top: auto;
  padding-top: 12px;
  flex-shrink: 0;
}
.action-btn {
  font-weight: 600;
  border-radius: 8px;
  height: 40px;
}
</style>
