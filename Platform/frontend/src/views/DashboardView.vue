<script setup lang="ts">
import { ref, computed, onMounted, onActivated, onUnmounted, watch } from 'vue'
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

function goToScenario(s: any) {
  router.push({ name: 'dashboard', query: { ...route.query, select: s.id } })
}

function closeScenarioConfig() {
  const query = { ...route.query }
  delete query.select
  router.replace({ name: 'dashboard', query })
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
  'copilot': t('agentLabels.copilot'),
  'dsh': t('agentLabels.dsh'),
  'jiuwenswarm': t('agentLabels.jiuwenswarm'),
  'deveco-coder': t('agentLabels.deveco-coder'),
}))

const ALL_FILTER = '__all__'
const selectedGroupFilter = ref<string>(ALL_FILTER)

const filterTabs = computed(() => [
  { key: ALL_FILTER, label: t('dashboard.allScenarios') },
  ...visibleGroups.value.map(g => ({ key: g.group, label: groupLabels.value[g.group] || g.category })),
])

const filteredScenarios = computed(() => {
  const list: { scenario: any; group: string }[] = []
  for (const g of visibleGroups.value) {
    if (selectedGroupFilter.value === ALL_FILTER || selectedGroupFilter.value === g.group) {
      for (const s of g.scenarios) {
        if (!isScenarioDisabled(s)) list.push({ scenario: s, group: g.group })
      }
    }
  }
  return list
})

watch(visibleGroups, (newVal) => {
  if (selectedGroupFilter.value !== ALL_FILTER && !newVal.some(g => g.group === selectedGroupFilter.value)) {
    selectedGroupFilter.value = ALL_FILTER
  }
})

function scenarioName(s: any): string {
  if (!s?.id) return s?.name || ''
  return t(`scenarioData.${s.id}.name`, s.name || '')
}

function scenarioDesc(s: any): string {
  if (!s?.id) return s?.description || ''
  return t(`scenarioData.${s.id}.description`, s.description || '')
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
      <div class="grid grid-cols-4 gap-4 mb-6">
        <div v-for="i in 4" :key="i" class="bg-white rounded-lg border border-[var(--border-card)] px-4 py-3">
          <div class="h-3 w-20 rounded bg-[#e8eaed] mb-2"></div>
          <div class="h-6 w-10 rounded bg-[#eef0f2]"></div>
        </div>
      </div>
      <!-- Skeleton scenario grid -->
      <div class="mb-8">
        <div class="flex items-center gap-2 mb-4">
          <div v-for="i in 4" :key="i" class="h-6 w-16 rounded-md bg-[#e8eaed]"></div>
        </div>
        <div class="grid grid-cols-6 gap-2.5">
          <div v-for="i in 12" :key="i" class="bg-white rounded-lg border border-[var(--border-card)] p-2.5">
            <div class="flex items-center gap-2.5">
              <div class="w-9 h-9 rounded-lg bg-[#f2f3f5]"></div>
              <div class="flex-1 space-y-1.5">
                <div class="h-3 w-20 rounded bg-[#e8eaed]"></div>
                <div class="h-2 w-12 rounded bg-[#eef0f2]"></div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
    <div v-else>
      <!-- Stat cards -->
      <div class="grid grid-cols-4 gap-4 mb-6">
        <div
          v-for="card in statCards"
          :key="card.label"
          class="bg-white rounded-lg border border-[var(--border-card)] px-4 py-3 hover:shadow-[var(--shadow-md)] transition-shadow duration-200"
        >
          <div class="text-[11px] text-[var(--text-muted)] font-medium mb-0.5">{{ card.label }}</div>
          <div class="text-[24px] font-semibold leading-none" :style="{ color: card.color }">{{ card.value }}</div>
        </div>
      </div>

      <AgentStatusBar
        class="mb-6"
        :selected-agent="selectedAgent"
        @select="selectedAgent = $event"
      />

      <!-- Scenario filter tabs + dense grid -->
      <div class="mb-6">
        <!-- Filter tabs -->
        <div class="flex items-center gap-2 mb-4 flex-wrap">
          <button
            v-for="tab in filterTabs" :key="tab.key"
            @click="selectedGroupFilter = tab.key"
            :class="['px-3 py-1 rounded-md text-[12px] font-medium transition-colors duration-150', selectedGroupFilter === tab.key ? 'bg-[var(--accent-blue)] text-white' : 'bg-[var(--bg-hover)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]']"
          >
            {{ tab.label }}
          </button>
        </div>

        <!-- Dense scenario grid -->
        <div class="grid grid-cols-6 gap-2.5">
          <div
            v-for="item in filteredScenarios" :key="item.scenario.id"
            @click="goToScenario(item.scenario)"
            class="group relative rounded-lg transition-all duration-200 border bg-white overflow-visible cursor-pointer border-[var(--border-card)] hover:border-[var(--accent-blue)] hover:shadow-[var(--shadow-md)]"
          >
            <div class="p-2.5 flex items-center gap-2.5">
              <div class="w-9 h-9 rounded-lg flex items-center justify-center shrink-0 text-[15px] leading-none overflow-hidden" :style="{ background: item.scenario.color + '15', color: item.scenario.color }">
                {{ item.scenario.icon }}
              </div>
              <div class="min-w-0 flex-1">
                <h4 class="text-[12px] font-semibold text-[var(--text-primary)] truncate leading-tight mb-0.5">{{ scenarioName(item.scenario) }}</h4>
                <span v-if="selectedGroupFilter === ALL_FILTER" class="block text-[9px] text-[var(--text-muted)] truncate overflow-hidden">{{ groupLabels[item.group] || item.group }}</span>
              </div>
            </div>
            <div class="absolute left-0 right-0 top-full z-20 mt-1 hidden group-hover:block">
              <div class="bg-white rounded-lg border border-[var(--border-card)] shadow-[var(--shadow-md)] p-3 text-left min-w-[220px]">
                <p class="text-[11px] text-[var(--text-secondary)] leading-relaxed mb-2">{{ scenarioDesc(item.scenario) }}</p>
                <div class="flex flex-wrap gap-1 mb-1">
                  <span class="text-[9px] px-1 py-0.5 rounded bg-[#f0f4ff] text-[var(--accent-blue)]">{{ t('scenarios.input') }}: {{ item.scenario.inputs.join(', ') || '-' }}</span>
                  <span class="text-[9px] px-1 py-0.5 rounded bg-[#0fff4] text-[var(--accent-green)]">{{ t('scenarios.output') }}: {{ item.scenario.outputs.join(', ') || '-' }}</span>
                </div>
                <div class="flex flex-wrap gap-0.5 mt-1">
                  <span v-for="agent in item.scenario.supported_agents" :key="agent" class="text-[9px] px-1 py-0.5 rounded bg-[#f7f8fa] text-[var(--text-muted)]">{{ agentLabels[agent] || agent }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div v-if="filteredScenarios.length === 0" class="text-[var(--text-muted)] text-[13px] py-12 text-center">
          {{ t('common.noData') }}
        </div>
      </div>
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
