<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getTask, cancelTask } from '../api'
import { usePipelineStream } from '../composables/usePipelineStream'
import type { TaskExecution } from '../types'
import PipelineFlow from '../components/PipelineFlow.vue'
import StdoutTerminal from '../components/StdoutTerminal.vue'
import NodeLogList from '../components/NodeLogList.vue'
import { ElButton, ElTag, ElMessage } from 'element-plus'

const route = useRoute()
const router = useRouter()
const taskIdRef = computed(() => route.params.taskId as string)
const task = ref<TaskExecution | null>(null)
const activeNodeId = ref<string | null>(null)
const autoScroll = ref(true)

const { stdoutLines, nodeStatuses, loopRounds, connected, connect, disconnect } = usePipelineStream(taskIdRef as any)

const currentRunningNodeId = computed(() => {
  if (!task.value) return null
  for (const node of task.value.pipeline.nodes) {
    if (node.status === 'in_progress') {
      return node.id
    }
  }
  return null
})

watch(currentRunningNodeId, (id) => {
  if (id && !activeNodeId.value) activeNodeId.value = id
})

function selectNode(nodeId: string) { activeNodeId.value = nodeId }

function getStdoutForNode(nodeId: string): string[] {
  if (stdoutLines.value[nodeId]) return stdoutLines.value[nodeId]
  return []
}

onMounted(async () => {
  const id = route.params.taskId as string
  try {
    const res = await getTask(id)
    task.value = res.data
    const runningNode = task.value.pipeline.nodes.find(n => n.status === 'in_progress')
    if (runningNode) activeNodeId.value = runningNode.id
    else {
      const lastCompletedIdx = task.value.pipeline.nodes.reduce((acc, n, i) => n.status === 'completed' ? i : acc, -1)
      if (lastCompletedIdx >= 0 && lastCompletedIdx + 1 < task.value.pipeline.nodes.length)
        activeNodeId.value = task.value.pipeline.nodes[lastCompletedIdx + 1].id
    }
    connect()
  } catch (e) {
    ElMessage.error('任务不存在')
    router.push({ name: 'dashboard' })
  }
})

async function handleCancel() {
  if (!task.value) return
  try {
    await cancelTask(task.value.id)
    ElMessage.success('任务已取消')
    const res = await getTask(task.value.id)
    task.value = res.data
  } catch (e) { console.error(e) }
}

const statusText = computed(() => {
  const s = task.value?.status
  if (s === 'running') return '运行中'
  if (s === 'completed') return '已完成'
  if (s === 'failed') return '失败'
  if (s === 'cancelled') return '已取消'
  return '已创建'
})

const statusColor = computed(() => {
  const s = task.value?.status
  if (s === 'running') return '#409EFF'
  if (s === 'completed') return '#67C23A'
  if (s === 'failed') return '#F56C6C'
  if (s === 'cancelled') return '#909399'
  return '#E6A23C'
})

function refreshTask() {
  if (!task.value) return
  getTask(task.value.id).then(res => { task.value = res.data })
}
</script>

<template>
  <div class="flex flex-col h-full" v-if="task">
    <!-- Header -->
    <header class="bg-white border-b border-gray-200 px-6 py-3 flex items-center justify-between shadow-sm">
      <div class="flex items-center gap-4">
        <h3 class="text-lg font-semibold text-gray-800">{{ task.scenario_name }}</h3>
        <el-tag :color="statusColor" effect="dark" size="small" class="!border-none">{{ statusText }}</el-tag>
        <span class="text-xs text-gray-400">{{ task.id }}</span>
        <span v-if="connected" class="text-xs text-green-500">WS Connected</span>
        <span v-else class="text-xs text-gray-400">WS Disconnected</span>
      </div>
      <div class="flex items-center gap-2">
        <el-button size="small" @click="refreshTask">刷新</el-button>
        <el-button v-if="task.status === 'running'" size="small" type="danger" @click="handleCancel">取消执行</el-button>
      </div>
    </header>

    <!-- Pipeline Flow -->
    <section class="bg-white border-b border-gray-200 px-6 py-4">
      <PipelineFlow
        :nodes="task.pipeline.nodes"
        :node-statuses="nodeStatuses"
        :loop-rounds="loopRounds"
        :active-node-id="activeNodeId"
        @node-click="selectNode"
      />
    </section>

    <!-- Split: Stdout + Node Logs -->
    <section class="flex-1 flex overflow-hidden">
      <div class="flex-1 flex flex-col min-w-0">
        <div class="px-4 py-2 bg-[#1e1e2e] text-white/80 text-xs flex items-center justify-between border-b border-white/5">
          <span>
            <span class="text-white/40 mr-2">当前输出</span>
            <span v-if="activeNodeId" class="font-mono text-[#00d2ff]">{{ activeNodeId }}</span>
            <span v-else class="text-white/30">未选中节点</span>
          </span>
          <label class="flex items-center gap-1 cursor-pointer">
            <input type="checkbox" v-model="autoScroll" class="accent-[#00d2ff]" /> 自动滚动
          </label>
        </div>
        <StdoutTerminal
          :lines="getStdoutForNode(activeNodeId || '')"
          :auto-scroll="autoScroll"
          :node-id="activeNodeId || ''"
          class="flex-1"
        />
      </div>
      <NodeLogList
        :nodes="task.pipeline.nodes"
        :node-statuses="nodeStatuses"
        :loop-rounds="loopRounds"
        :active-node-id="activeNodeId"
        @select="selectNode"
        class="w-[280px] border-l border-gray-200 bg-white"
      />
    </section>
  </div>
  <div v-else class="flex items-center justify-center h-full text-gray-400">加载任务数据...</div>
</template>