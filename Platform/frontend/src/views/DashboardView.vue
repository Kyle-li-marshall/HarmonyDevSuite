<script setup lang="ts">
import { ref, computed, onMounted, onActivated, onUnmounted } from 'vue'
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
let refreshTimer: number | null = null

async function loadData() {
  try {
    const [taskRes, scRes] = await Promise.all([getTasks(), getScenarios()])
    tasks.value = taskRes.data
    scenarios.value = scRes.data
  } catch (e) { console.error(e) }
  finally { loading.value = false }
}

const stats = computed(() => ({
  total: tasks.value.length,
  running: tasks.value.filter(t => t.status === 'running').length,
  completed: tasks.value.filter(t => t.status === 'completed').length,
  failed: tasks.value.filter(t => t.status === 'failed').length,
}))

onMounted(() => {
  loadData()
  // Auto-refresh task list every 5 seconds so Recent Tasks stays in sync
  refreshTimer = window.setInterval(loadData, 5000)
})

onActivated(() => {
  // Refresh when navigating back to dashboard via keep-alive
  loadData()
})

onUnmounted(() => {
  if (refreshTimer) clearInterval(refreshTimer)
})

function goToTask(id: string) { router.push({ name: 'pipeline', params: { taskId: id } }) }
function goToScenario(id: string) { router.push({ name: 'scenarios', query: { select: id } }) }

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
  { label: t('dashboard.totalTasks'), value: stats.value.total, icon: 'clipboard', color: 'var(--accent-blue)' },
  { label: t('dashboard.running'), value: stats.value.running, icon: 'play', color: 'var(--accent-cyan)' },
  { label: t('dashboard.completed'), value: stats.value.completed, icon: 'check-circle', color: 'var(--accent-green)' },
  { label: t('dashboard.failed'), value: stats.value.failed, icon: 'warning', color: 'var(--accent-red)' },
])
</script>

<template>
  <div class="p-8 max-w-[1400px] mx-auto animate-fade-in">
    <!-- Page header -->
    <div class="mb-8">
      <h2 class="text-[20px] font-semibold text-[var(--text-primary)]">{{ t('dashboard.title') }}</h2>
      <p class="text-[13px] text-[var(--text-secondary)] mt-1">{{ t('dashboard.subtitle') }}</p>
    </div>

    <div v-if="loading" class="text-center py-24 text-[var(--text-muted)]">
      <div class="inline-block w-5 h-5 border-2 border-[var(--accent-blue)] border-t-transparent rounded-full animate-spin mb-3" />
      <p class="text-[13px]">{{ t('common.loading') }}</p>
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

      <!-- Quick Start -->
      <section class="mb-10">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-[15px] font-semibold text-[var(--text-primary)]">{{ t('dashboard.quickStart') }}</h3>
          <span
            class="text-[12px] text-[var(--accent-blue)] cursor-pointer hover:underline"
            @click="router.push({ name: 'scenarios' })"
          >
            {{ t('common.viewAll') || '查看全部 →' }}
          </span>
        </div>
        <div class="grid grid-cols-5 gap-4">
          <ScenarioCard v-for="s in scenarios" :key="s.id" :scenario="s" @click="goToScenario(s.id)" />
        </div>
      </section>

      <!-- Recent Tasks -->
      <section>
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-[15px] font-semibold text-[var(--text-primary)]">{{ t('dashboard.recentTasks') }}</h3>
          <span
            class="text-[12px] text-[var(--accent-blue)] cursor-pointer hover:underline"
            @click="router.push({ name: 'history' })"
          >
            {{ t('common.viewAll') || '查看全部 →' }}
          </span>
        </div>

        <div v-if="tasks.length === 0"
          class="text-[var(--text-muted)] text-[13px] py-16 text-center bg-white rounded-lg border border-[var(--border-card)]"
        >
          {{ t('history.noTasks') }}
        </div>

        <div v-else class="bg-white rounded-lg border border-[var(--border-card)] overflow-hidden">
          <div
            v-for="task in tasks.slice(0, 8)"
            :key="task.id"
            @click="goToTask(task.id)"
            class="flex items-center px-5 py-3.5 cursor-pointer hover:bg-[var(--bg-hover)] transition-colors border-b border-[var(--border-subtle)] last:border-0"
          >
            <!-- Status -->
            <span :class="[
              'w-2 h-2 rounded-full shrink-0',
              task.status === 'running' ? 'bg-[var(--accent-cyan)] animate-pulse' :
              task.status === 'completed' ? 'bg-[var(--accent-green)]' :
              task.status === 'failed' ? 'bg-[var(--accent-red)]' : 'bg-[#c9cdd4]',
            ]" />
            <!-- Name -->
            <div class="flex-1 min-w-0 ml-3">
              <span class="text-[13px] text-[var(--text-primary)] font-medium">{{ task.scenario_name || task.id }}</span>
            </div>
            <!-- Progress -->
            <div class="flex items-center gap-2">
              <div class="w-16 h-1 bg-[#f2f3f5] rounded-full overflow-hidden">
                <div
                  class="h-full rounded-full"
                  :style="{
                    width: task.total_nodes ? `${(task.completed_nodes / task.total_nodes * 100)}%` : '0%',
                    backgroundColor: task.status === 'completed' ? 'var(--accent-green)' : task.status === 'failed' ? 'var(--accent-red)' : 'var(--accent-cyan)',
                  }"
                />
              </div>
              <span class="text-[11px] text-[var(--text-muted)] font-mono w-10 text-right">{{ task.completed_nodes }}/{{ task.total_nodes }}</span>
            </div>
            <!-- Duration -->
            <span class="text-[11px] text-[var(--text-muted)] font-mono w-16 text-right">{{ formatDuration(task.duration_seconds) }}</span>
            <!-- Time -->
            <span class="text-[11px] text-[var(--text-muted)] w-16 text-right">{{ formatTime(task.created_at) }}</span>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>
