<script setup lang="ts">
import { ref, computed, onMounted, onActivated, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { getTasks, getScenarioGroups } from '../api'
import type { CodingAgentType, TaskSummary, ScenarioGroup } from '../types'
import { isScenarioAvailable, isScenarioGroupVisible } from '../features/scenarios/availability'
import AgentStatusBar from '../components/AgentStatusBar.vue'
import ScenarioSelectView from './ScenarioSelectView.vue'

const { t } = useI18n()
const router = useRouter()
const route = useRoute()
const tasks = ref<TaskSummary[]>([])
const groups = ref<ScenarioGroup[]>([])
const selectedAgent = ref<CodingAgentType>('opencode')
const loading = ref(true)
let refreshTimer: number | null = null

async function loadData() {
  try {
    const [taskRes, groupRes] = await Promise.all([getTasks(), getScenarioGroups()])
    tasks.value = taskRes.data
    groups.value = groupRes.data
  } catch (e) { console.error(e) }
  finally { loading.value = false }
}

const stats = computed(() => ({
  total: tasks.value.length,
  running: tasks.value.filter(t => t.status === 'running').length,
  completed: tasks.value.filter(t => t.status === 'completed').length,
  failed: tasks.value.filter(t => t.status === 'failed').length,
}))

const visibleGroups = computed(() => groups.value.filter(group => isScenarioGroupVisible(group.group)))

const activeScenario = computed(() => {
  const selectedId = typeof route.query.select === 'string' ? route.query.select : ''
  if (!selectedId) return null
  for (const group of visibleGroups.value) {
    const scenario = group.scenarios.find(item => item.id === selectedId)
    if (scenario) return scenario
  }
  return null
})

onMounted(() => {
  loadData()
  refreshTimer = window.setInterval(loadData, 5000)
})

onActivated(() => { loadData() })
onUnmounted(() => { if (refreshTimer) clearInterval(refreshTimer) })

function isScenarioDisabled(s: any): boolean {
  return !isScenarioAvailable(s)
}

function goToTask(id: string) { router.push({ name: 'pipeline', params: { taskId: id } }) }
function goToScenario(s: any) {
  if (isScenarioDisabled(s)) return
  router.push({ name: 'dashboard', query: { ...route.query, select: s.id } })
}

function closeScenarioConfig() {
  const query = { ...route.query }
  delete query.select
  router.replace({ name: 'dashboard', query })
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return '-'
  if (seconds < 60) return `${Math.round(seconds)}s`
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`
  return `${Math.floor(seconds / 3600)}h ${Math.round((seconds % 3600) / 60)}m`
}

function formatTime(dateStr: string): string {
  const d = new Date(dateStr)
  const now = new Date()
  const diffMs = now.getTime() - d.getTime()
  const diffMins = Math.floor(diffMs / 60000)
  if (diffMins < 1) return t('common.live')
  if (diffMins < 60) return `${diffMins}m ago`
  const diffHours = Math.floor(diffMins / 60)
  if (diffHours < 24) return `${diffHours}h ago`
  return `${d.getMonth() + 1}/${d.getDate()}`
}

const statCards = computed(() => [
  { label: t('dashboard.totalTasks'), value: stats.value.total, color: 'var(--accent-blue)' },
  { label: t('dashboard.running'), value: stats.value.running, color: 'var(--accent-cyan)' },
  { label: t('dashboard.completed'), value: stats.value.completed, color: 'var(--accent-green)' },
  { label: t('dashboard.failed'), value: stats.value.failed, color: 'var(--accent-red)' },
])

const groupLabels = computed<Record<string, string>>(() => ({
  'full-migration': t('groupLabels.full-migration'),
  'incremental-migration': t('groupLabels.incremental-migration'),
  'incremental-feature': t('groupLabels.incremental-feature'),
  'd2c': t('groupLabels.d2c'),
  'evaluation': t('groupLabels.evaluation'),
  'e2e-test': t('groupLabels.e2e-test'),
  'dfx-stability': t('groupLabels.dfx-stability'),
  'dfx-performance': t('groupLabels.dfx-performance'),
  'custom': t('groupLabels.custom'),
}))

const agentLabels = computed<Record<string, string>>(() => ({
  'opencode': t('agentLabels.opencode'),
  'jiuwenswarm': t('agentLabels.jiuwenswarm'),
  'deveco-coder': t('agentLabels.deveco-coder'),
}))

function scenarioName(s: any): string {
  if (!s?.id) return s?.name || ''
  return t(`scenarioData.${s.id}.name`, s.name || '')
}

function scenarioDesc(s: any): string {
  if (!s?.id) return s?.description || ''
  return t(`scenarioData.${s.id}.description`, s.description || '')
}

function nodeName(node: any): string {
  if (node?.name) return node.name
  if (!node?.id) return ''
  return t(`nodeData.${node.id}.name`)
}

function taskScenarioName(task: TaskSummary): string {
  if (task.scenario_id) return t(`scenarioData.${task.scenario_id}.name`, task.scenario_name || '')
  return task.scenario_name || task.id
}
</script>

<template>
  <div
    class="p-8 max-w-[1400px] mx-auto animate-fade-in"
    data-testid="dashboard-view"
    :data-selected-scenario="activeScenario?.id || ''"
  >
    <!-- Page header -->
    <div class="mb-8">
      <h2 class="text-[20px] font-semibold text-[var(--text-primary)]">{{ t('dashboard.title') }}</h2>
      <p class="text-[13px] text-[var(--text-secondary)] mt-1">{{ t('dashboard.subtitle') }}</p>
    </div>

    <div v-if="loading" class="animate-pulse">
      <!-- Skeleton stat cards -->
      <div class="grid grid-cols-4 gap-5 mb-10">
        <div v-for="i in 4" :key="i" class="bg-white rounded-lg border border-[var(--border-card)] px-6 py-5">
          <div class="h-3 w-20 rounded bg-[#e8eaed] mb-2"></div>
          <div class="h-8 w-12 rounded bg-[#eef0f2]"></div>
        </div>
      </div>
      <!-- Skeleton scenario groups -->
      <div class="mb-8">
        <div class="h-4 w-32 rounded bg-[#e8eaed] mb-4"></div>
        <div class="grid grid-cols-4 gap-3">
          <div v-for="i in 8" :key="i" class="bg-white rounded-lg border border-[var(--border-card)] p-3">
            <div class="flex items-center gap-3">
              <div class="w-10 h-10 rounded-lg bg-[#f2f3f5]"></div>
              <div class="flex-1 space-y-1.5">
                <div class="h-3 w-20 rounded bg-[#e8eaed]"></div>
                <div class="h-2 w-12 rounded bg-[#eef0f2]"></div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <!-- Skeleton recent tasks -->
      <div>
        <div class="h-4 w-28 rounded bg-[#e8eaed] mb-4"></div>
        <div class="bg-white rounded-lg border border-[var(--border-card)] overflow-hidden">
          <div v-for="i in 5" :key="i" class="flex items-center px-5 py-3.5 border-b border-[var(--border-subtle)] last:border-0">
            <div class="w-2 h-2 rounded-full bg-[#e8eaed]"></div>
            <div class="flex-1 ml-3"><div class="h-3 w-40 rounded bg-[#e8eaed]"></div></div>
            <div class="h-2 w-16 rounded bg-[#eef0f2]"></div>
            <div class="h-2 w-10 rounded bg-[#eef0f2] ml-2"></div>
            <div class="h-2 w-12 rounded bg-[#eef0f2] ml-5"></div>
          </div>
        </div>
      </div>
    </div>
    <div v-else>
      <!-- Stat cards -->
      <div class="grid grid-cols-4 gap-5 mb-10">
        <div
          v-for="card in statCards"
          :key="card.label"
          class="bg-white rounded-lg border border-[var(--border-card)] px-6 py-5 hover:shadow-[var(--shadow-md)] transition-shadow duration-200"
        >
          <div class="text-[12px] text-[var(--text-muted)] font-medium mb-1">{{ card.label }}</div>
          <div class="text-[32px] font-semibold leading-none" :style="{ color: card.color }">{{ card.value }}</div>
        </div>
      </div>

      <AgentStatusBar
        class="mb-10"
        :selected-agent="selectedAgent"
        @select="selectedAgent = $event"
      />

      <!-- Scenario groups -->
      <section v-for="g in visibleGroups" :key="g.group" class="mb-8">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-[15px] font-semibold text-[var(--text-primary)]">{{ groupLabels[g.group] || g.category }}</h3>
          <span class="text-[12px] text-[var(--text-muted)]">{{ g.scenarios.length }} scenarios</span>
        </div>
        <div class="grid grid-cols-4 gap-3">
          <div
            v-for="s in g.scenarios" :key="s.id"
            @click="goToScenario(s)"
            :class="['group relative rounded-lg transition-all duration-200 border bg-white overflow-visible', isScenarioDisabled(s) ? 'opacity-40 cursor-not-allowed border-[var(--border-card)]' : 'cursor-pointer border-[var(--border-card)] hover:border-[var(--accent-blue)] hover:shadow-[var(--shadow-md)]']"
          >
            <div class="p-3 flex items-center gap-3">
              <div class="w-10 h-10 rounded-lg flex items-center justify-center shrink-0 text-base leading-none overflow-hidden" :style="{ background: s.color + '15', color: s.color }">
                {{ s.icon }}
              </div>
              <div class="min-w-0 flex-1">
                <h4 class="text-[12px] font-semibold text-[var(--text-primary)] truncate leading-tight mb-0.5">{{ scenarioName(s) }}</h4>
                <div class="flex items-center gap-1">
                  <span class="text-[10px] text-[var(--text-muted)]">{{ s.pipeline.nodes.length }} nodes</span>
                  <div class="flex gap-0.5 ml-auto">
                    <span v-for="(node, i) in s.pipeline.nodes.slice(0, 6)" :key="i"
                      class="w-1.5 h-1.5 rounded-full"
                      :style="{ background: node.remediation ? '#9C27B0' : s.color + '60' }"
                      :title="nodeName(node) + (node.remediation ? ' (loop)' : '')" />
                    <span v-if="s.pipeline.nodes.length > 6" class="text-[8px] text-[var(--text-muted)]">+{{ s.pipeline.nodes.length - 6 }}</span>
                  </div>
                </div>
              </div>
            </div>
            <div class="absolute left-0 right-0 top-full z-20 mt-1 hidden group-hover:block">
              <div class="bg-white rounded-lg border border-[var(--border-card)] shadow-[var(--shadow-md)] p-3 text-left">
                <p class="text-[11px] text-[var(--text-secondary)] leading-relaxed mb-2">{{ scenarioDesc(s) }}</p>
                <div class="flex flex-wrap gap-1 mb-1">
                  <span class="text-[9px] px-1 py-0.5 rounded bg-[#f0f4ff] text-[var(--accent-blue)]">{{ t('scenarios.input') }}: {{ s.inputs.join(', ') || '-' }}</span>
                  <span class="text-[9px] px-1 py-0.5 rounded bg-[#0fff4] text-[var(--accent-green)]">{{ t('scenarios.output') }}: {{ s.outputs.join(', ') || '-' }}</span>
                </div>
                <div class="flex flex-wrap gap-0.5 mt-1">
                  <span v-for="agent in s.supported_agents" :key="agent" class="text-[9px] px-1 py-0.5 rounded bg-[#f7f8fa] text-[var(--text-muted)]">{{ agentLabels[agent] || agent }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- Recent Tasks -->
      <section>
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-[15px] font-semibold text-[var(--text-primary)]">{{ t('dashboard.recentTasks') }}</h3>
          <span class="text-[12px] text-[var(--accent-blue)] cursor-pointer hover:underline" @click="router.push({ name: 'history' })">
            {{ t('common.viewAll') || '查看全部 →' }}
          </span>
        </div>

        <div v-if="tasks.length === 0" class="text-[var(--text-muted)] text-[13px] py-16 text-center bg-white rounded-lg border border-[var(--border-card)]">
          {{ t('history.noTasks') }}
        </div>

        <div v-else class="bg-white rounded-lg border border-[var(--border-card)] overflow-hidden">
          <div
            v-for="task in tasks.slice(0, 8)" :key="task.id"
            @click="goToTask(task.id)"
            class="flex items-center px-5 py-3.5 cursor-pointer hover:bg-[var(--bg-hover)] transition-colors border-b border-[var(--border-subtle)] last:border-0"
          >
            <span :class="['w-2 h-2 rounded-full shrink-0', task.status === 'running' ? 'bg-[var(--accent-cyan)] animate-pulse' : task.status === 'completed' ? 'bg-[var(--accent-green)]' : task.status === 'failed' ? 'bg-[var(--accent-red)]' : 'bg-[#c9cdd4]']" />
            <div class="flex-1 min-w-0 ml-3">
              <span class="text-[13px] text-[var(--text-primary)] font-medium">{{ taskScenarioName(task) }}</span>
            </div>
            <div class="flex items-center gap-2">
              <div class="w-16 h-1 bg-[#f2f3f5] rounded-full overflow-hidden">
                <div class="h-full rounded-full" :style="{ width: task.total_nodes ? `${(task.completed_nodes / task.total_nodes * 100)}%` : '0%', backgroundColor: task.status === 'completed' ? 'var(--accent-green)' : task.status === 'failed' ? 'var(--accent-red)' : 'var(--accent-cyan)' }" />
              </div>
              <span class="text-[11px] text-[var(--text-muted)] font-mono w-10 text-right">{{ task.completed_nodes }}/{{ task.total_nodes }}</span>
            </div>
            <span class="text-[11px] text-[var(--text-muted)] font-mono w-16 text-right">{{ formatDuration(task.duration_seconds) }}</span>
            <span class="text-[11px] text-[var(--text-muted)] w-16 text-right">{{ formatTime(task.created_at) }}</span>
          </div>
        </div>
      </section>
    </div>
  </div>

  <ScenarioSelectView
    embedded
    :scenario="activeScenario"
    :preferred-agent="selectedAgent"
    @agent-selected="selectedAgent = $event"
    @closed="closeScenarioConfig"
  />
</template>
