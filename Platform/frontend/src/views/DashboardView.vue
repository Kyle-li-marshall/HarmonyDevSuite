<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { getTasks, getScenarios } from '../api'
import type { TaskSummary, Scenario } from '../types'
import ScenarioCard from '../components/ScenarioCard.vue'

const { t } = useI18n()
const router = useRouter()
const tasks = ref<TaskSummary[]>([])
const scenarios = ref<Scenario[]>([])
const loading = ref(true)

const stats = computed(() => ({
  total: tasks.value.length,
  running: tasks.value.filter(t => t.status === 'running').length,
  completed: tasks.value.filter(t => t.status === 'completed').length,
  failed: tasks.value.filter(t => t.status === 'failed').length,
}))

onMounted(async () => {
  try {
    const [taskRes, scRes] = await Promise.all([getTasks(), getScenarios()])
    tasks.value = taskRes.data
    scenarios.value = scRes.data
  } catch (e) { console.error(e) }
  finally { loading.value = false }
})

function goToTask(id: string) { router.push({ name: 'pipeline', params: { taskId: id } }) }
function goToScenario(id: string) { router.push({ name: 'scenarios', query: { select: id } }) }

const statCards = computed(() => [
  { label: t('nav.scenarios'), value: scenarios.value.length, icon: 'grid', color: 'var(--accent-blue)' },
  { label: t('dashboard.running'), value: stats.value.running, icon: 'play', color: 'var(--accent-cyan)' },
  { label: t('dashboard.completed'), value: stats.value.completed, icon: 'check', color: 'var(--accent-green)' },
  { label: t('dashboard.failed'), value: stats.value.failed, icon: 'x', color: 'var(--accent-red)' },
])
</script>

<template>
  <div class="p-6 max-w-[1400px] mx-auto animate-fade-in">
    <div class="mb-4">
      <h2 class="text-lg font-semibold text-[var(--text-primary)]">{{ t('dashboard.title') }}</h2>
      <p class="text-xs text-[var(--text-secondary)] mt-0.5">{{ t('dashboard.subtitle') }}</p>
    </div>

    <div v-if="loading" class="text-center py-20 text-[var(--text-muted)]">{{ t('common.loading') }}</div>
    <div v-else>
      <div class="grid grid-cols-4 gap-3 mb-4">
        <div v-for="card in statCards" :key="card.label"
          class="bg-white rounded-lg border border-[var(--border-card)] p-3 shadow-[var(--shadow-sm)] hover:shadow-[var(--shadow-md)] transition-shadow">
          <div class="text-[10px] text-[var(--text-muted)] uppercase tracking-wider font-medium">{{ card.label }}</div>
          <div class="text-[22px] font-bold mt-1" :style="{ color: card.color }">{{ card.value }}</div>
        </div>
      </div>

      <div class="mb-4">
        <h3 class="text-[14px] font-semibold text-[var(--text-primary)] mb-3">{{ t('dashboard.quickStart') }}</h3>
        <div class="grid grid-cols-5 gap-3">
          <ScenarioCard v-for="s in scenarios" :key="s.id" :scenario="s" @click="goToScenario(s.id)" />
        </div>
      </div>

      <div>
        <h3 class="text-[14px] font-semibold text-[var(--text-primary)] mb-3">{{ t('dashboard.recentTasks') }}</h3>
        <div v-if="tasks.length === 0" class="text-[var(--text-muted)] text-xs py-8 text-center bg-white rounded-lg border border-[var(--border-card)]">{{ t('history.noTasks') }}</div>
        <div v-else class="bg-white rounded-lg border border-[var(--border-card)] shadow-[var(--shadow-sm)] divide-y divide-[var(--border-subtle)]">
          <div v-for="t in tasks.slice(0, 5)" :key="t.id" @click="goToTask(t.id)"
            class="flex items-center justify-between px-4 py-2.5 cursor-pointer hover:bg-[var(--bg-page)] transition-colors">
            <div class="flex items-center gap-2.5">
              <span :class="[
                'w-2 h-2 rounded-full',
                t.status === 'running' ? 'bg-[var(--accent-cyan)] animate-pulse' : t.status === 'completed' ? 'bg-[var(--accent-green)]' : t.status === 'failed' ? 'bg-[var(--accent-red)]' : 'bg-gray-300',
              ]" />
              <span class="text-[12px] font-medium text-[var(--text-primary)]">{{ t.scenario_name || t.id }}</span>
            </div>
            <span class="text-[11px] text-[var(--text-muted)] font-mono">{{ t.completed_nodes }}/{{ t.total_nodes }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>