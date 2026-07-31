<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import { Delete } from '@element-plus/icons-vue'
import { getTasks, deleteTask as deleteTaskApi } from '../api'
import type { TaskSummary, TaskStatus } from '../types'

const { t } = useI18n()
const router = useRouter()
const tasks = ref<TaskSummary[]>([])
const loading = ref(true)
const filterStatus = ref<string>('all')
const deletingTaskId = ref<string | null>(null)

const filteredTasks = computed(() => {
  if (filterStatus.value === 'all') return tasks.value
  return tasks.value.filter(t => t.status === filterStatus.value)
})

onMounted(async () => {
  try {
    const res = await getTasks()
    tasks.value = res.data
  } catch (e) { console.error(e) }
  finally { loading.value = false }
})

function goToTask(id: string) { router.push({ name: 'pipeline', params: { taskId: id } }) }

async function removeTask(task: TaskSummary) {
  if (task.status === 'running') {
    ElMessage.warning(t('history.deleteRunning'))
    return
  }
  try {
    await ElMessageBox.confirm(
      t('history.deleteConfirm', { name: scenarioName(task), id: task.id }),
      t('history.deleteTitle'),
      {
        confirmButtonText: t('history.delete'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      },
    )
    deletingTaskId.value = task.id
    await deleteTaskApi(task.id)
    tasks.value = tasks.value.filter(item => item.id !== task.id)
    ElMessage.success(t('history.deleteSuccess'))
  } catch (error: any) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error(error?.response?.data?.detail || t('history.deleteFailed'))
  } finally {
    deletingTaskId.value = null
  }
}

function statusLabel(s: TaskStatus): string {
  const map: Record<string, string> = {
    created: t('pipeline.created'),
    running: t('pipeline.running'),
    paused: t('pipeline.created'),
    completed: t('pipeline.completed'),
    failed: t('pipeline.failed'),
    cancelled: t('pipeline.cancelled'),
    interrupted: t('pipeline.interrupted'),
  }
  return map[s] || s
}

function scenarioName(task: TaskSummary): string {
  if (task.scenario_id) return t(`scenarioData.${task.scenario_id}.name`, task.scenario_name || '')
  return task.scenario_name || task.id
}

function statusDotClass(s: TaskStatus): string {
  return {
    running: 'bg-[var(--accent-cyan)] animate-pulse',
    completed: 'bg-[var(--accent-green)]',
    failed: 'bg-[var(--accent-red)]',
    cancelled: 'bg-gray-300',
    created: 'bg-[var(--accent-orange)]',
    paused: 'bg-gray-300',
    interrupted: 'bg-[var(--accent-orange)]',
  }[s] || 'bg-gray-300'
}

function statusBadgeClass(s: TaskStatus): string {
  const map: Record<string, string> = {
    running: 'bg-cyan-50 text-[var(--accent-cyan)]',
    completed: 'bg-green-50 text-[var(--accent-green)]',
    failed: 'bg-red-50 text-[var(--accent-red)]',
    cancelled: 'bg-gray-50 text-gray-500',
    created: 'bg-orange-50 text-[var(--accent-orange)]',
    paused: 'bg-gray-50 text-gray-500',
    interrupted: 'bg-orange-50 text-[var(--accent-orange)]',
  }
  return map[s] || 'bg-gray-50 text-gray-500'
}

const filterOptions = ['all', 'completed', 'running', 'failed'] as const
</script>

<template>
  <div class="p-8 max-w-[1200px] mx-auto animate-fade-in">
    <div class="mb-6 flex items-center justify-between">
      <h2 class="text-xl font-semibold text-[var(--text-primary)]">{{ t('history.title') }}</h2>
      <div class="flex gap-2">
        <button v-for="st in filterOptions" :key="st"
          @click="filterStatus = st"
          :class="[
            'px-3 py-1.5 text-[12px] rounded-[6px] transition-all duration-150 font-medium',
            filterStatus === st
              ? 'bg-[var(--accent-blue)] text-white shadow-sm'
              : 'bg-white text-[var(--text-secondary)] border border-[var(--border-card)] hover:border-[var(--text-muted)]',
          ]">
          {{ st === 'all' ? t('historyFilter.all') : statusLabel(st as TaskStatus) }}
        </button>
      </div>
    </div>
    <div v-if="loading" class="space-y-3 animate-pulse">
      <div v-for="i in 6" :key="i" class="bg-white rounded-xl border border-[var(--border-card)] p-4">
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-3">
            <div class="w-2.5 h-2.5 rounded-full bg-[#e8eaed]"></div>
            <div class="h-3 w-40 rounded bg-[#e8eaed]"></div>
            <div class="h-4 w-16 rounded bg-[#eef0f2]"></div>
          </div>
          <div class="flex items-center gap-5">
            <div class="h-3 w-10 rounded bg-[#eef0f2]"></div>
            <div class="h-3 w-10 rounded bg-[#eef0f2]"></div>
            <div class="h-3 w-24 rounded bg-[#eef0f2]"></div>
          </div>
        </div>
      </div>
    </div>
    <div v-else-if="filteredTasks.length === 0" class="text-center py-16 text-[var(--text-muted)] bg-white rounded-xl border border-[var(--border-card)]">{{ t('history.noTasks') }}</div>
    <div v-else class="space-y-3">
      <div v-for="task in filteredTasks" :key="task.id" @click="goToTask(task.id)"
        class="bg-white rounded-xl border border-[var(--border-card)] shadow-[var(--shadow-sm)] p-4 cursor-pointer hover:shadow-[var(--shadow-md)] hover:border-[var(--text-muted)] transition-all duration-150">
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-3">
            <span :class="['w-2.5 h-2.5 rounded-full', statusDotClass(task.status)]" />
            <span class="text-[14px] font-medium text-[var(--text-primary)]">{{ scenarioName(task) }}</span>
            <span :class="['px-2 py-0.5 rounded-[4px] text-[11px] font-medium', statusBadgeClass(task.status)]">{{ statusLabel(task.status) }}</span>
          </div>
          <div class="flex items-center gap-5 text-[12px] text-[var(--text-muted)]">
            <span class="font-mono">{{ task.completed_nodes }}/{{ task.total_nodes }}</span>
            <span v-if="task.duration_seconds">{{ Math.round(task.duration_seconds / 60) }}min</span>
            <span>{{ new Date(task.created_at).toLocaleString() }}</span>
            <el-button
              text
              type="danger"
              :icon="Delete"
              :loading="deletingTaskId === task.id"
              :disabled="task.status === 'running'"
              :title="task.status === 'running' ? t('history.deleteRunning') : t('history.delete')"
              @click.stop="removeTask(task)"
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
