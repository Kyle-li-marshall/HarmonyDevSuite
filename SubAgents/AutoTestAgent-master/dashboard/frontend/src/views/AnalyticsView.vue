<template>
  <div class="analytics-page">
    <div class="page-header">
      <div class="header-left">
        <h1 class="page-title">数据分析</h1>
      </div>
      <div class="header-right">
        <UiButton class="refresh-btn" :loading="loading" @click="fetchData">
          <svg width="15" height="15" viewBox="0 0 15 15" fill="none"><path d="M1.5 7.5a6 6 0 0 1 10.2-4.3M13.5 7.5a6 6 0 0 1-10.2 4.3" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/><path d="M11.7 1v2.2H9.5M3.3 14v-2.2h2.2" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </UiButton>
      </div>
    </div>

    <div v-if="loading && !overview" class="loading-state">
      <div class="loading-spinner"></div>
      <p>加载中...</p>
    </div>

    <template v-else>
      <div class="overview-row">
        <div class="overview-card">
          <span class="ov-value">{{ overview?.total_cases_executed || 0 }}</span>
          <span class="ov-label">总执行用例</span>
        </div>
        <div class="overview-card">
          <span class="ov-value" :class="passRateClass">{{ overview?.pass_rate || 0 }}%</span>
          <span class="ov-label">整体通过率</span>
        </div>
        <div class="overview-card">
          <span class="ov-value">{{ formatDuration(overview?.avg_duration || 0) }}</span>
          <span class="ov-label">平均耗时</span>
        </div>
        <div class="overview-card">
          <span class="ov-value text-danger">{{ errorData?.total_failures || 0 }}</span>
          <span class="ov-label">失败总数</span>
        </div>
      </div>

      <div class="charts-row">
        <div class="chart-card chart-wide">
          <h3 class="chart-title">用例执行趋势</h3>
          <div class="chart-wrap">
            <svg :viewBox="`0 0 ${chartWidth} ${chartHeight}`" class="line-chart">
              <g v-for="(line, i) in gridLines" :key="'g'+i">
                <line :x1="chartPad" :y1="line.y" :x2="chartWidth - 10" :y2="line.y" stroke="#e8ebef" stroke-width="0.5" />
                <text :x="chartPad - 4" :y="line.y + 3" text-anchor="end" class="chart-label">{{ line.label }}</text>
              </g>
              <polyline v-if="failPoints.length > 1" :points="failPoints" fill="none" stroke="#cf222e" stroke-width="2" stroke-linejoin="round" />
              <polyline v-if="passPoints.length > 1" :points="passPoints" fill="none" stroke="#2da44e" stroke-width="2" stroke-linejoin="round" />
              <g v-for="(p, i) in failDots" :key="'fd'+i">
                <circle :cx="p.x" :cy="p.y" r="3" fill="#cf222e" />
                <title>{{ p.label }}: {{ p.value }} 失败</title>
              </g>
              <g v-for="(p, i) in passDots" :key="'pd'+i">
                <circle :cx="p.x" :cy="p.y" r="3" fill="#2da44e" />
                <title>{{ p.label }}: {{ p.value }} 通过</title>
              </g>
              <g v-for="(lbl, i) in xLabels" :key="'xl'+i">
                <text :x="lbl.x" :y="chartHeight - 2" text-anchor="middle" class="chart-label-x">{{ lbl.text }}</text>
              </g>
            </svg>
            <div class="chart-legend">
              <span class="legend-item"><span class="legend-dot" style="background:#2da44e"></span>通过</span>
              <span class="legend-item"><span class="legend-dot" style="background:#cf222e"></span>失败</span>
            </div>
          </div>
        </div>

        <div class="chart-card chart-narrow">
          <h3 class="chart-title">执行时长分布</h3>
          <div class="bar-chart-wrap">
            <div v-for="b in durationDist" :key="b.label" class="bar-row">
              <span class="bar-label">{{ b.label }}</span>
              <div class="bar-track">
                <div class="bar-fill" :style="{ width: barWidth(b.count) + '%' }"></div>
              </div>
              <span class="bar-count">{{ b.count }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="charts-row">
        <div class="chart-card chart-narrow">
          <h3 class="chart-title">结果分布</h3>
          <div class="donut-wrap" v-if="statusTotal > 0">
            <svg viewBox="0 0 120 120" class="donut-chart">
              <circle cx="60" cy="60" r="50" fill="none" stroke="#e8ebef" stroke-width="16" />
              <circle cx="60" cy="60" r="50" fill="none" stroke="#2da44e" stroke-width="16"
                :stroke-dasharray="`${passArc} ${circumference - passArc}`"
                stroke-dashoffset="0" transform="rotate(-90 60 60)" />
              <circle cx="60" cy="60" r="50" fill="none" stroke="#cf222e" stroke-width="16"
                :stroke-dasharray="`${failArc} ${circumference - failArc}`"
                :stroke-dashoffset="`-${passArc}`" transform="rotate(-90 60 60)" />
              <text x="60" y="56" text-anchor="middle" class="donut-value">{{ overview?.pass_rate || 0 }}%</text>
              <text x="60" y="72" text-anchor="middle" class="donut-label">通过率</text>
            </svg>
            <div class="donut-legend">
              <div class="dl-item"><span class="dl-dot" style="background:#2da44e"></span><span>通过 {{ trends?.status_distribution?.PASS || 0 }}</span></div>
              <div class="dl-item"><span class="dl-dot" style="background:#cf222e"></span><span>失败 {{ trends?.status_distribution?.FAIL || 0 }}</span></div>
              <div class="dl-item"><span class="dl-dot" style="background:#e8ebef"></span><span>未知 {{ trends?.status_distribution?.UNKNOWN || 0 }}</span></div>
            </div>
          </div>
          <div v-else class="chart-empty">暂无数据</div>
        </div>

        <div class="chart-card chart-wide">
          <h3 class="chart-title">
            错误聚合 Top {{ Math.min((errorData?.errors || []).length, 10) }}
            <span class="error-total-badge">{{ errorData?.total_failures || 0 }} 次失败</span>
          </h3>
          <div class="error-list" v-if="errorData?.errors?.length">
            <div v-for="(err, idx) in errorData.errors.slice(0, 10)" :key="idx" class="error-item" @click="toggleErrorDetail(idx)">
              <div class="error-header">
                <span class="error-rank">#{{ idx + 1 }}</span>
                <span class="error-reason">{{ err.reason }}</span>
                <span class="error-count">{{ err.count }} 次</span>
                <span class="error-pct">{{ err.percentage }}%</span>
                <svg :class="['error-arrow', { open: expandedError === idx }]" width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M3 5l3 3 3-3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </div>
              <div class="error-bar-wrap">
                <div class="error-bar" :style="{ width: err.percentage + '%' }"></div>
              </div>
              <div v-if="expandedError === idx" class="error-detail">
                <div v-for="(occ, oi) in err.occurrences" :key="oi" class="occ-item">
                  <span class="occ-category">{{ occ.category }}</span>
                  <span class="occ-name">{{ occ.case_name }}</span>
                  <span class="occ-time">{{ formatTime(occ.start_time) }}</span>
                </div>
              </div>
            </div>
          </div>
          <div v-else class="chart-empty">暂无失败记录</div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { UiButton, Toast } from '@/ui'
import { getErrorAggregation, getAnalyticsTrends, getAnalyticsOverview } from '@/api'
import type { ErrorAggregation, AnalyticsTrends, AnalyticsOverview } from '@/types'

const loading = ref(false)
const errorData = ref<ErrorAggregation | null>(null)
const trends = ref<AnalyticsTrends | null>(null)
const overview = ref<AnalyticsOverview | null>(null)
const expandedError = ref<number | null>(null)

const chartWidth = 600
const chartHeight = 200
const chartPad = 40

const passRateClass = computed(() => {
  const r = overview.value?.pass_rate || 0
  if (r >= 80) return 'text-success'
  if (r >= 50) return 'text-warning'
  return 'text-danger'
})

const statusTotal = computed(() => {
  const d = trends.value?.status_distribution
  if (!d) return 0
  return d.PASS + d.FAIL + d.UNKNOWN
})

const circumference = 2 * Math.PI * 50

const passArc = computed(() => {
  if (!statusTotal.value) return 0
  return ((trends.value?.status_distribution?.PASS || 0) / statusTotal.value) * circumference
})

const failArc = computed(() => {
  if (!statusTotal.value) return 0
  return ((trends.value?.status_distribution?.FAIL || 0) / statusTotal.value) * circumference
})

const dailyCases = computed(() => trends.value?.daily_cases || [])

const maxCaseCount = computed(() => {
  const arr = dailyCases.value
  if (!arr.length) return 1
  return Math.max(...arr.map(d => Math.max(d.pass, d.fail)), 1)
})

function chartX(i: number, total: number): number {
  if (total <= 1) return chartPad
  return chartPad + (i / (total - 1)) * (chartWidth - chartPad - 10)
}

function chartY(val: number): number {
  return chartHeight - 24 - (val / maxCaseCount.value) * (chartHeight - 40)
}

const passPoints = computed(() => {
  const arr = dailyCases.value
  if (!arr.length) return ''
  return arr.map((d, i) => `${chartX(i, arr.length)},${chartY(d.pass)}`).join(' ')
})

const failPoints = computed(() => {
  const arr = dailyCases.value
  if (!arr.length) return ''
  return arr.map((d, i) => `${chartX(i, arr.length)},${chartY(d.fail)}`).join(' ')
})

const passDots = computed(() => {
  const arr = dailyCases.value
  if (!arr.length) return []
  return arr.map((d, i) => ({ x: chartX(i, arr.length), y: chartY(d.pass), label: d.date, value: d.pass }))
})

const failDots = computed(() => {
  const arr = dailyCases.value
  if (!arr.length) return []
  return arr.map((d, i) => ({ x: chartX(i, arr.length), y: chartY(d.fail), label: d.date, value: d.fail }))
})

const gridLines = computed(() => {
  const max = maxCaseCount.value
  const step = Math.max(1, Math.ceil(max / 4))
  const lines = []
  for (let v = 0; v <= max; v += step) {
    lines.push({ y: chartY(v), label: String(v) })
  }
  return lines
})

const xLabels = computed(() => {
  const arr = dailyCases.value
  if (!arr.length) return []
  const step = Math.max(1, Math.floor(arr.length / 6))
  return arr.filter((_, i) => i % step === 0 || i === arr.length - 1).map((d) => {
    const idx = arr.indexOf(d)
    return { x: chartX(idx, arr.length), text: d.date.slice(5) }
  })
})

const durationDist = computed(() => trends.value?.duration_distribution || [])

const maxDurCount = computed(() => {
  const arr = durationDist.value
  if (!arr.length) return 1
  return Math.max(...arr.map(b => b.count), 1)
})

function barWidth(count: number): number {
  return Math.max(2, (count / maxDurCount.value) * 100)
}

function formatDuration(sec: number): string {
  if (sec < 60) return `${Math.round(sec)}s`
  return `${Math.round(sec / 60)}m`
}

function formatTime(iso: string): string {
  if (!iso) return ''
  try { return new Date(iso).toLocaleString('zh-CN') } catch { return iso }
}

function toggleErrorDetail(idx: number) {
  expandedError.value = expandedError.value === idx ? null : idx
}

async function fetchData() {
  loading.value = true
  try {
    const [e, t, o] = await Promise.all([getErrorAggregation(), getAnalyticsTrends(30), getAnalyticsOverview()])
    errorData.value = e
    trends.value = t
    overview.value = o
  } catch (err) {
    console.error('加载分析数据失败:', err)
    Toast.error('加载分析数据失败')
  } finally {
    loading.value = false
  }
}

onMounted(() => fetchData())
</script>

<style>
.analytics-page { padding: 28px 32px; min-height: 100vh; animation: fadeInPage 0.3s ease; }
.analytics-page .page-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 24px; }
.analytics-page .header-left { display: flex; align-items: baseline; gap: 12px; }
.analytics-page .header-right { display: flex; align-items: center; gap: 10px; }
.analytics-page .page-title { font-size: 22px; font-weight: 700; color: var(--text-primary); letter-spacing: -0.5px; }
.analytics-page .refresh-btn { width: 34px; height: 34px; padding: 0; display: flex; align-items: center; justify-content: center; border-color: var(--border-subtle); background: var(--card-bg); border-radius: 8px; color: var(--text-muted); transition: all 0.2s; }
.analytics-page .refresh-btn:hover { border-color: var(--accent); color: var(--accent); }

.analytics-page .loading-state { display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 100px 0; color: var(--text-muted); gap: 14px; }
.analytics-page .loading-spinner { width: 28px; height: 28px; border: 3px solid var(--border-subtle); border-top-color: var(--accent); border-radius: 50%; animation: spin 0.7s linear infinite; }

.overview-row { display: flex; gap: 12px; margin-bottom: 20px; }
.overview-card { flex: 1; background: var(--card-bg); border: 1px solid var(--border-subtle); border-radius: 12px; padding: 20px; display: flex; flex-direction: column; align-items: center; gap: 6px; }
.ov-value { font-size: 28px; font-weight: 700; color: var(--text-primary); }
.ov-label { font-size: 13px; color: var(--text-muted); }
.text-success { color: var(--success) !important; }
.text-warning { color: var(--warning) !important; }
.text-danger { color: var(--danger) !important; }

.charts-row { display: flex; gap: 16px; margin-bottom: 20px; }
.chart-card { background: var(--card-bg); border: 1px solid var(--border-subtle); border-radius: 12px; padding: 20px; }
.chart-wide { flex: 2; }
.chart-narrow { flex: 1; min-width: 280px; }
.chart-title { font-size: 15px; font-weight: 700; color: var(--text-primary); margin-bottom: 16px; display: flex; align-items: center; gap: 10px; }
.chart-empty { color: var(--text-muted); font-size: 14px; padding: 40px 0; text-align: center; }

.chart-wrap { position: relative; }
.line-chart { width: 100%; height: auto; }
.chart-label { font-size: 10px; fill: var(--text-muted); }
.chart-label-x { font-size: 9px; fill: var(--text-muted); }
.chart-legend { display: flex; gap: 16px; justify-content: center; margin-top: 8px; }
.legend-item { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-muted); }
.legend-dot { width: 8px; height: 8px; border-radius: 50%; }

.bar-chart-wrap { display: flex; flex-direction: column; gap: 10px; }
.bar-row { display: flex; align-items: center; gap: 10px; }
.bar-label { font-size: 12px; color: var(--text-muted); width: 52px; text-align: right; flex-shrink: 0; }
.bar-track { flex: 1; height: 18px; background: var(--hover-bg); border-radius: 4px; overflow: hidden; }
.bar-fill { height: 100%; background: var(--accent); border-radius: 4px; transition: width 0.5s ease; }
.bar-count { font-size: 12px; color: var(--text-primary); font-weight: 600; width: 32px; text-align: right; }

.donut-wrap { display: flex; align-items: center; gap: 20px; }
.donut-chart { width: 120px; height: 120px; flex-shrink: 0; }
.donut-value { font-size: 18px; font-weight: 700; fill: var(--text-primary); }
.donut-label { font-size: 10px; fill: var(--text-muted); }
.donut-legend { display: flex; flex-direction: column; gap: 8px; }
.dl-item { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--text-secondary); }
.dl-dot { width: 10px; height: 10px; border-radius: 3px; flex-shrink: 0; }

.error-total-badge { font-size: 12px; font-weight: 500; color: var(--danger); background: rgba(207, 34, 46, 0.08); padding: 2px 10px; border-radius: 20px; }
.error-list { display: flex; flex-direction: column; gap: 8px; }
.error-item { background: var(--bg); border-radius: 10px; padding: 12px 16px; cursor: pointer; transition: background 0.15s; }
.error-item:hover { background: var(--hover-bg); }
.error-header { display: flex; align-items: center; gap: 10px; }
.error-rank { font-size: 12px; font-weight: 700; color: var(--danger); width: 28px; flex-shrink: 0; }
.error-reason { flex: 1; font-size: 14px; font-weight: 600; color: var(--text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.error-count { font-size: 13px; font-weight: 700; color: var(--text-primary); flex-shrink: 0; }
.error-pct { font-size: 12px; color: var(--text-muted); flex-shrink: 0; width: 44px; text-align: right; }
.error-arrow { flex-shrink: 0; color: var(--text-muted); transition: transform 0.2s; }
.error-arrow.open { transform: rotate(180deg); }
.error-bar-wrap { height: 3px; background: var(--border-subtle); border-radius: 2px; margin-top: 8px; overflow: hidden; }
.error-bar { height: 100%; background: var(--danger); border-radius: 2px; transition: width 0.5s ease; }
.error-detail { margin-top: 10px; border-top: 1px solid var(--border-subtle); padding-top: 10px; }
.occ-item { display: flex; align-items: center; gap: 10px; padding: 6px 0; font-size: 13px; }
.occ-category { font-size: 12px; font-weight: 600; color: var(--accent); background: var(--accent-soft); padding: 1px 8px; border-radius: 4px; flex-shrink: 0; }
.occ-name { flex: 1; color: var(--text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.occ-time { font-size: 12px; color: var(--text-muted); flex-shrink: 0; }
</style>
