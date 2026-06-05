<script setup lang="ts">
import type { PipelineNode, NodeStatus } from '../types'

const props = defineProps<{
  nodes: PipelineNode[]
  nodeStatuses: Record<string, string>
  loopRounds: Record<string, { round: number; max_rounds: number }>
  activeNodeId: string | null
}>()

const emit = defineEmits<{
  (e: 'node-click', nodeId: string): void
}>()

function getStatus(node: PipelineNode): NodeStatus {
  if (props.nodeStatuses[node.id]) return props.nodeStatuses[node.id] as NodeStatus
  return node.status
}

function getStatusClass(status: NodeStatus): string {
  const map: Record<string, string> = {
    'in_progress': 'bg-blue-500 text-white shadow-blue-200 shadow-lg animate-pulse',
    'completed': 'bg-green-500 text-white shadow-green-200 shadow-md',
    'failed': 'bg-red-500 text-white shadow-red-200 shadow-md',
    'skipped': 'bg-gray-200 text-gray-500',
  }
  return map[status] || 'bg-gray-100 text-gray-400 border border-gray-200'
}

function getIcon(status: NodeStatus): string {
  const map: Record<string, string> = {
    'completed': '✓', 'failed': '✗', 'in_progress': '⟳', 'skipped': '—',
  }
  return map[status] || '○'
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return ''
  if (seconds < 60) return `${Math.round(seconds)}s`
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`
  return `${Math.floor(seconds / 3600)}h${Math.round((seconds % 3600) / 60)}m`
}

function isNodeActive(nodeId: string): boolean {
  return props.activeNodeId === nodeId
}

function getSubNodeKey(parentId: string, subNode: PipelineNode): string {
  const lr = props.loopRounds[parentId]
  if (lr) return `${parentId}_round${lr.round}_${subNode.id}`
  return subNode.id
}
</script>

<template>
  <div class="overflow-x-auto py-2">
    <div class="flex items-center gap-4 min-w-max">
      <template v-for="(node, idx) in nodes" :key="node.id">
        <!-- Regular Node -->
        <div
          v-if="!node.is_loop"
          @click="emit('node-click', node.id)"
          :class="[
            'relative flex flex-col items-center gap-1.5 px-4 py-3 rounded-xl cursor-pointer transition-all duration-300',
            getStatusClass(getStatus(node)),
            isNodeActive(node.id) ? 'ring-2 ring-blue-400 scale-105' : '',
          ]"
        >
          <div class="text-lg font-bold">{{ getIcon(getStatus(node)) }}</div>
          <div class="text-xs font-medium whitespace-nowrap">{{ node.name }}</div>
          <div v-if="node.duration_seconds" class="text-xs opacity-70">{{ formatDuration(node.duration_seconds) }}</div>
          <div v-if="node.skill" class="text-xs opacity-50 truncate max-w-[100px]">{{ node.skill }}</div>
        </div>

        <!-- Loop Node -->
        <div
          v-else
          @click="emit('node-click', node.id)"
          :class="[
            'relative flex flex-col items-center gap-1 px-4 py-3 rounded-xl cursor-pointer transition-all duration-300',
            getStatusClass(getStatus(node)),
            isNodeActive(node.id) ? 'ring-2 ring-purple-400 scale-105' : '',
            node.is_loop ? 'border-2 border-purple-300' : '',
          ]"
        >
          <div class="flex items-center gap-1">
            <span class="text-lg font-bold">↻</span>
            <span v-if="loopRounds[node.id]" class="text-xs opacity-70">
              R{{ loopRounds[node.id].round }}/{{ loopRounds[node.id].max_rounds }}
            </span>
          </div>
          <div class="text-xs font-medium whitespace-nowrap">{{ node.name }}</div>
          <div class="flex gap-1 mt-1">
            <div v-for="sn in node.sub_nodes" :key="sn.id"
              :class="[
                'w-5 h-5 rounded text-xs flex items-center justify-center',
                getStatusClass(getStatus(sn)),
              ]"
              :title="sn.name"
            >
              {{ getIcon(getStatus(sn)) }}
            </div>
          </div>
          <div v-if="node.duration_seconds" class="text-xs opacity-70">{{ formatDuration(node.duration_seconds) }}</div>
        </div>

        <!-- Arrow -->
        <div v-if="idx < nodes.length - 1" class="flex items-center text-gray-300">
          <svg class="w-6 h-4" viewBox="0 0 24 24"><path d="M5 12h14M12 5l7 7-7 7" fill="none" stroke="currentColor" stroke-width="2" /></svg>
        </div>
      </template>
    </div>
  </div>
</template>