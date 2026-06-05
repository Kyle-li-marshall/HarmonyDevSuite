<script setup lang="ts">
import type { PipelineNode, NodeStatus } from '../types'

const props = defineProps<{
  nodes: PipelineNode[]
  nodeStatuses: Record<string, string>
  loopRounds: Record<string, { round: number; max_rounds: number }>
  activeNodeId: string | null
}>()

const emit = defineEmits<{
  (e: 'select', nodeId: string): void
}>()

function getStatus(node: PipelineNode): NodeStatus {
  if (props.nodeStatuses[node.id]) return props.nodeStatuses[node.id] as NodeStatus
  return node.status
}

function getStatusColor(status: NodeStatus): string {
  const map: Record<string, string> = {
    'in_progress': 'bg-blue-500', 'completed': 'bg-green-500',
    'failed': 'bg-red-500', 'skipped': 'bg-gray-300',
  }
  return map[status] || 'bg-gray-200'
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return '—'
  if (seconds < 60) return `${Math.round(seconds)}s`
  return `${Math.round(seconds / 60)}m${Math.round(seconds % 60)}s`
}

function hasStdout(nodeId: string): boolean {
  return props.nodeStatuses[nodeId] === 'in_progress' || props.nodeStatuses[nodeId] === 'completed'
}

function getSubNodeKey(parentId: string, subNode: PipelineNode): string {
  const lr = props.loopRounds[parentId]
  if (lr) return `${parentId}_round${lr.round}_${subNode.id}`
  return subNode.id
}
</script>

<template>
  <div class="overflow-auto h-full">
    <div class="px-3 py-2 text-xs font-semibold text-gray-500 uppercase tracking-wide">节点日志</div>
    <div v-for="node in nodes" :key="node.id" class="mb-1">
      <div v-if="!node.is_loop"
        @click="emit('select', node.id)"
        :class="[
          'flex items-center gap-2 px-3 py-2 rounded-md cursor-pointer transition-colors',
          activeNodeId === node.id ? 'bg-blue-50 border border-blue-200' : 'hover:bg-gray-50',
        ]"
      >
        <span :class="['w-2.5 h-2.5 rounded-full', getStatusColor(getStatus(node))]" />
        <span class="text-xs font-medium text-gray-700 flex-1">{{ node.name }}</span>
        <span class="text-xs text-gray-400">{{ formatDuration(node.duration_seconds) }}</span>
        <span v-if="hasStdout(node.id)" class="text-xs text-blue-400">▶</span>
      </div>
      <div v-else>
        <div @click="emit('select', node.id)"
          :class="[
            'flex items-center gap-2 px-3 py-2 rounded-md cursor-pointer transition-colors',
            activeNodeId === node.id ? 'bg-purple-50 border border-purple-200' : 'hover:bg-gray-50',
          ]"
        >
          <span :class="['w-2.5 h-2.5 rounded-full', getStatusColor(getStatus(node))]" />
          <span class="text-xs font-medium text-gray-700 flex-1">↻ {{ node.name }}</span>
          <span v-if="loopRounds[node.id]" class="text-xs text-purple-500">
            R{{ loopRounds[node.id].round }}/{{ loopRounds[node.id].max_rounds }}
          </span>
          <span class="text-xs text-gray-400">{{ formatDuration(node.duration_seconds) }}</span>
        </div>
        <div v-for="sn in node.sub_nodes" :key="sn.id" class="ml-6">
          <div @click="emit('select', getSubNodeKey(node.id, sn))"
            :class="[
              'flex items-center gap-2 px-3 py-1.5 rounded-md cursor-pointer transition-colors',
              activeNodeId === getSubNodeKey(node.id, sn) ? 'bg-blue-50 border border-blue-200' : 'hover:bg-gray-50',
            ]"
          >
            <span :class="['w-2 h-2 rounded-full', getStatusColor(getStatus(sn))]" />
            <span class="text-xs text-gray-600 flex-1">{{ sn.name }}</span>
            <span v-if="hasStdout(getSubNodeKey(node.id, sn))" class="text-xs text-blue-400">▶</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>