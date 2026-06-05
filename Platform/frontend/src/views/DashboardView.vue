<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { getTasks, getScenarios } from '../api'
import type { TaskSummary, Scenario } from '../types'
import ScenarioCard from '../components/ScenarioCard.vue'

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

function goToTask(id: string) { router.push({ name: 'pipeline', params: { taskId } }) }
function goToScenario(id: string) { router.push({ name: 'scenarios', query: { select: id } }) }
</script>

<template>
  <div class="p-6 max-w-[1200px] mx-auto">
    <div class="mb-8">
      <h2 class="text-2xl font-bold text-gray-800">仪表盘</h2>
      <p class="text-sm text-gray-500 mt-1">安卓跨端自动化转换平台 — 鸿蒙 / Compose / KMP</p>
    </div>
    <div class="grid grid-cols-4 gap-4 mb-8">
      <div class="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
        <div class="text-xs text-gray-400 uppercase tracking-wide">可用场景</div>
        <div class="text-2xl font-bold text-[#1a1a2e] mt-2">{{ scenarios.length }}</div>
      </div>
      <div class="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
        <div class="text-xs text-gray-400 uppercase tracking-wide">运行中</div>
        <div class="text-2xl font-bold text-blue-600 mt-2">{{ stats.running }}</div>
      </div>
      <div class="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
        <div class="text-xs text-gray-400 uppercase tracking-wide">已完成</div>
        <div class="text-2xl font-bold text-green-600 mt-2">{{ stats.completed }}</div>
      </div>
      <div class="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
        <div class="text-xs text-gray-400 uppercase tracking-wide">失败</div>
        <div class="text-2xl font-bold text-red-500 mt-2">{{ stats.failed }}</div>
      </div>
    </div>
    <div class="mb-8">
      <h3 class="text-lg font-semibold text-gray-700 mb-4">快速转换</h3>
      <div class="grid grid-cols-2 lg:grid-cols-3 gap-4">
        <ScenarioCard v-for="s in scenarios" :key="s.id" :scenario="s" @click="goToScenario(s.id)" />
      </div>
    </div>
    <div>
      <h3 class="text-lg font-semibold text-gray-700 mb-4">最近执行</h3>
      <div v-if="tasks.length === 0" class="text-gray-400 text-sm py-8 text-center">暂无记录</div>
      <div v-else class="bg-white rounded-xl shadow-sm divide-y divide-gray-50">
        <div v-for="t in tasks.slice(0, 5)" :key="t.id" @click="goToTask(t.id)"
          class="flex items-center justify-between px-5 py-3 cursor-pointer hover:bg-gray-50">
          <div class="flex items-center gap-3">
            <span :class="['w-2 h-2 rounded-full', t.status === 'running' ? 'bg-blue-500 animate-pulse' : t.status === 'completed' ? 'bg-green-500' : t.status === 'failed' ? 'bg-red-500' : 'bg-gray-300']" />
            <span class="text-sm font-medium text-gray-700">{{ t.scenario_name || t.id }}</span>
          </div>
          <span class="text-xs text-gray-400">{{ t.completed_nodes }}/{{ t.total_nodes }}</span>
        </div>
      </div>
    </div>
  </div>
</template>