<script setup lang="ts">
import type { PipelineNode, NodeStatus } from '../types'

const props = defineProps<{
  nodes: PipelineNode[]
  nodeStatuses: Record<string, string>
  nodeDurations: Record<string, number | null>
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

function nodeStyle(status: NodeStatus): Record<string, string> {
  const map: Record<string, Record<string, string>> = {
    in_progress: { bg: 'rgba(6,182,212,0.08)', border: 'var(--accent-cyan)', color: 'var(--accent-cyan)' },
    completed: { bg: 'rgba(52,199,89,0.08)', border: 'var(--accent-green)', color: 'var(--accent-green)' },
    failed: { bg: 'rgba(239,68,68,0.08)', border: 'var(--accent-red)', color: 'var(--accent-red)' },
    skipped: { bg: 'rgba(160,166,180,0.06)', border: 'var(--border-card)', color: 'var(--text-muted)' },
    pending: { bg: 'rgba(160,166,180,0.06)', border: 'var(--border-card)', color: 'var(--text-muted)' },
    created: { bg: 'rgba(249,115,22,0.08)', border: 'var(--accent-orange)', color: 'var(--accent-orange)' },
  }
  return map[status] || { bg: 'rgba(160,166,180,0.06)', border: 'var(--border-card)', color: 'var(--text-muted)' }
}

function getIcon(status: NodeStatus): string {
  const map: Record<string, string> = { completed: '✓', failed: '✗', in_progress: '⟳', skipped: '—', pending: '○', created: '○' }
  return map[status] || '○'
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return ''
  if (seconds < 60) return `${Math.round(seconds)}s`
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`
  return `${Math.floor(seconds / 3600)}h${Math.round((seconds % 3600) / 60)}m`
}

function getDuration(node: PipelineNode): number | null {
  if (props.nodeDurations[node.id] != null) return props.nodeDurations[node.id]
  return node.duration_seconds
}

function getSubNodeKey(parentId: string, subNode: PipelineNode): string {
  const lr = props.loopRounds[parentId]
  if (lr) return `${parentId}_round${lr.round}_${subNode.id}`
  return subNode.id
}
</script>

<template>
  <div class="overflow-x-auto py-2 px-6">
    <div class="flex items-center gap-3 min-w-max">
      <template v-for="(node, idx) in nodes" :key="node.id">
        <div
          v-if="!node.is_loop"
          @click="emit('node-click', node.id)"
          :class="[
            'relative flex flex-col items-center gap-1.5 px-4 py-3 rounded-xl cursor-pointer transition-all duration-200 min-w-[120px]',
            activeNodeId === node.id ? 'scale-[1.03] shadow-md ring-2 ring-[var(--accent-blue)]/40' : '',
          ]"
          :style="{
            backgroundColor: nodeStyle(getStatus(node)).bg,
            borderWidth: '2px',
            borderStyle: 'solid',
            borderColor: activeNodeId === node.id ? 'var(--accent-blue)' : nodeStyle(getStatus(node)).border,
            color: nodeStyle(getStatus(node)).color,
          }"
        >
          <div class="text-[15px] font-bold">{{ getIcon(getStatus(node)) }}</div>
          <div class="text-[12px] font-medium whitespace-nowrap">{{ node.name }}</div>
          <div v-if="getDuration(node)" class="text-[11px] opacity-60">{{ formatDuration(getDuration(node)) }}</div>
        </div>

        <div
          v-else
          @click="emit('node-click', node.id)"
          :class="[
            'relative flex flex-col items-center gap-1 px-4 py-3 rounded-xl cursor-pointer transition-all duration-200 min-w-[140px]',
            activeNodeId === node.id ? 'scale-[1.03] shadow-md ring-2 ring-[var(--accent-purple)]/40' : '',
          ]"
          :style="{
            backgroundColor: nodeStyle(getStatus(node)).bg,
            borderWidth: '2px',
            borderStyle: 'solid',
            borderColor: activeNodeId === node.id ? 'var(--accent-purple)' : 'rgba(139,92,246,0.35)',
            color: nodeStyle(getStatus(node)).color,
          }"
        >
          <div class="flex items-center gap-1">
            <span class="text-[15px] font-bold">↻</span>
            <span v-if="loopRounds[node.id]" class="text-[11px] opacity-70">R{{ loopRounds[node.id].round }}/{{ loopRounds[node.id].max_rounds }}</span>
          </div>
          <div class="text-[12px] font-medium whitespace-nowrap">{{ node.name }}</div>
          <div class="flex gap-1 mt-1">
            <div v-for="sn in node.sub_nodes" :key="sn.id"
              :style="{
                backgroundColor: nodeStyle(getStatus(sn)).bg,
                borderColor: nodeStyle(getStatus(sn)).border,
                color: nodeStyle(getStatus(sn)).color,
              }"
              class="w-5 h-5 rounded text-[10px] flex items-center justify-center border"
              :title="sn.name"
            >{{ getIcon(getStatus(sn)) }}</div>
          </div>
          <div v-if="getDuration(node)" class="text-[11px] opacity-60">{{ formatDuration(getDuration(node)) }}</div>
        </div>

        <div v-if="idx < nodes.length - 1" class="flex items-center text-[var(--text-muted)]">
          <svg class="w-5 h-3" viewBox="0 0 24 12"><path d="M2 6h16M14 2l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" /></svg>
        </div>
      </template>
    </div>
  </div>
</template>