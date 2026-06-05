<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { getTasks } from '../api'
import type { TaskSummary, TaskStatus } from '../types'

const router = useRouter()
const tasks = ref<TaskSummary[]>([])
const loading = ref(true)
const filterStatus = ref<string>('all')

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

function goToTask(id: string) { router.push({ name: 'pipeline', params: { taskId } }) }

function statusText(s: TaskStatus): string {
  return { created: '已创建', running: '运行中', paused: '暂停', completed: '已完成', failed: '失败', cancelled: '已取消' }[s] || s
}

function statusColor(s: TaskStatus): string {
  return { running: '#409EFF', completed: '#67C23A', failed: '#F56C6C', cancelled: '#909399', created: '#E6A23C', paused: '#909399' }[s] || '#909399'
}
</script>

<template>
  <div class="p-6 max-w-[1200px] mx-auto">
    <div class="mb-6 flex items-center justify-between">
      <h2 class="text-2xl font-bold text-gray-800">历史记录</h2>
      <div class="flex gap-2">
        <button v-for="st in ['all', 'completed', 'running', 'failed']" :key="st"
          @click="filterStatus = st"
          :class="[
            'px-3 py-1 text-xs rounded-md transition-colors',
            filterStatus === st ? 'bg-[#1a1a2e] text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200',
          ]">
          {{ st === 'all' ? '全部' : statusText(st as TaskStatus) }}
        </button>
      </div>
    </div>
    <div v-if="loading" class="text-center py-16 text-gray-400">加载中...</div>
    <div v-else-if="filteredTasks.length === 0" class="text-center py-16 text-gray-300">暂无记录</div>
    <div v-else class="bg-white rounded-xl shadow-sm divide-y divide-gray-50">
      <div v-for="task in filteredTasks" :key="task.id" @click="goToTask(task.id)"
        class="flex items-center justify-between px-5 py-4 cursor-pointer hover:bg-gray-50">
        <div class="flex items-center gap-3">
          <span :style="{ backgroundColor: statusColor(task.status) }" class="w-2.5 h-2.5 rounded-full" />
          <span class="text-sm font-medium text-gray-700">{{ task.scenario_name || task.id }}</span>
          <span class="text-xs text-gray-400 font-mono">{{ task.id }}</span>
        </div>
        <div class="flex items-center gap-4 text-xs text-gray-400">
          <span>{{ task.completed_nodes }}/{{ task.total_nodes }}</span>
          <span v-if="task.duration_seconds">{{ Math.round(task.duration_seconds / 60) }}min</span>
          <span>{{ new Date(task.created_at).toLocaleString('zh-CN') }}</span>
        </div>
      </div>
    </div>
  </div>
</template>