<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import type { PipelineNode, NodeStatus } from '../types'

const { t } = useI18n()

const props = defineProps<{
  nodes: PipelineNode[]
  nodeStatuses: Record<string, string>
  nodeDurations: Record<string, number | null>
  nodeStartTimes: Record<string, number | null>
  loopRounds: Record<string, { round: number; max_rounds: number }>
  migrateValidateRounds: Record<string, { round: number; max_rounds: number }>
  activeNodeId: string | null
}>()

const emit = defineEmits<{
  (e: 'select', nodeId: string): void
}>()

function nodeName(node: PipelineNode | null | undefined): string {
  if (node?.name) return node.name
  if (!node?.id) return ''
  return t(`nodeData.${node.id}.name`)
}

function getStatus(node: PipelineNode): NodeStatus {
  if (props.nodeStatuses[node.id]) return props.nodeStatuses[node.id] as NodeStatus
  return node.status
}

function dotColor(status: NodeStatus): string {
  const map: Record<string, string> = {
    in_progress: 'var(--accent-cyan)', completed: 'var(--accent-green)',
    failed: 'var(--accent-red)', skipped: 'var(--text-muted)',
    pending: 'var(--text-muted)', created: 'var(--accent-orange)',
  }
  return map[status] || 'var(--text-muted)'
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return ''
  if (seconds < 60) return `${Math.round(seconds)}s`
  return `${Math.round(seconds / 60)}m`
}

function hasStdout(nodeId: string): boolean {
  return props.nodeStatuses[nodeId] === 'in_progress' || props.nodeStatuses[nodeId] === 'completed'
}

function getDuration(node: PipelineNode): number | null {
  if (props.nodeDurations[node.id] != null) return props.nodeDurations[node.id]
  if (node.duration_seconds != null) return node.duration_seconds
  // For in_progress nodes, compute live elapsed time from started_at
  const status = props.nodeStatuses[node.id] || node.status
  if (status === 'in_progress') {
    const startTime = props.nodeStartTimes[node.id] ?? (node.started_at ? new Date(node.started_at).getTime() : null)
    if (startTime != null && !isNaN(startTime)) {
      return (Date.now() - startTime) / 1000
    }
  }
  return null
}

/* ── Live timer for in_progress nodes ── */
const tick = ref(0)
let liveTimer: ReturnType<typeof setInterval> | null = null
onMounted(() => {
  liveTimer = setInterval(() => { tick.value++ }, 1000)
})
onUnmounted(() => {
  if (liveTimer) clearInterval(liveTimer)
})

function getSubNodeKey(parentId: string, subNode: PipelineNode): string {
  const lr = props.loopRounds[parentId]
  if (lr) return `${parentId}_round${lr.round}_${subNode.id}`
  return subNode.id
}

function getNodeRound(nodeId: string): { round: number; max_rounds: number } | undefined {
  const runtimeRound = props.migrateValidateRounds[nodeId] || props.loopRounds[nodeId]
  if (runtimeRound) return runtimeRound
  // Default R0/N badge for loop-capable nodes before the first runtime broadcast.
  const node = props.nodes.find((n: any) => n.id === nodeId)
  if (node && (node.loop_back_to || (node.max_rounds && node.max_rounds > 1))) {
    return { round: 0, max_rounds: node.max_rounds || 3 }
  }
  return undefined
}
</script>

<template>
  <div class="overflow-auto h-full" :data-tick="tick">
    <div class="px-4 py-2 text-[11px] font-semibold text-[var(--text-muted)] uppercase tracking-wider border-b border-[var(--border-subtle)]">{{ t('pipeline.nodeList') }}</div>
    <div v-for="node in nodes" :key="node.id" class="px-3">
      <div v-if="!node.is_loop"
        @click="emit('select', node.id)"
        :class="[
          'flex items-center gap-2.5 px-2.5 py-2.5 rounded-lg cursor-pointer transition-all my-1',
          activeNodeId === node.id ? 'bg-[var(--accent-blue)]/10 ring-1 ring-[var(--accent-blue)]/30' : 'hover:bg-[var(--bg-page)]',
        ]"
      >
        <span :style="{ backgroundColor: dotColor(getStatus(node)) }" class="w-2.5 h-2.5 rounded-full shrink-0"></span>
        <span class="text-[12px] font-medium text-[var(--text-primary)] flex-1">{{ nodeName(node) }}</span>
        <span v-if="getNodeRound(node.id)" class="text-[11px] text-[var(--accent-purple)] font-medium">
          R{{ getNodeRound(node.id)?.round }}/{{ getNodeRound(node.id)?.max_rounds }}
        </span>
        <span v-if="getDuration(node)" class="text-[11px] text-[var(--text-muted)]">{{ formatDuration(getDuration(node)) }}</span>
        <span v-if="hasStdout(node.id)" class="text-[11px] text-[var(--accent-blue)]">▶</span>
      </div>
      <div v-else>
        <div @click="emit('select', node.id)"
          :class="[
            'flex items-center gap-2.5 px-2.5 py-2.5 rounded-lg cursor-pointer transition-all my-1',
            activeNodeId === node.id ? 'bg-[var(--accent-purple)]/10 ring-1 ring-[var(--accent-purple)]/30' : 'hover:bg-[var(--bg-page)]',
          ]"
        >
          <span :style="{ backgroundColor: dotColor(getStatus(node)) }" class="w-2.5 h-2.5 rounded-full shrink-0"></span>
          <span class="text-[12px] font-medium text-[var(--text-primary)] flex-1">↻ {{ nodeName(node) }}</span>
          <span v-if="getNodeRound(node.id)" class="text-[11px] text-[var(--accent-purple)] font-medium">
            R{{ getNodeRound(node.id)?.round }}/{{ getNodeRound(node.id)?.max_rounds }}
          </span>
          <span v-if="getDuration(node)" class="text-[11px] text-[var(--text-muted)]">{{ formatDuration(getDuration(node)) }}</span>
        </div>
        <div v-for="sn in node.sub_nodes" :key="sn.id" class="ml-7">
          <div @click="emit('select', getSubNodeKey(node.id, sn))"
            :class="[
              'flex items-center gap-2 px-2 py-1.5 rounded-md cursor-pointer transition-all my-0.5',
              activeNodeId === getSubNodeKey(node.id, sn) ? 'bg-[var(--accent-blue)]/10' : 'hover:bg-[var(--bg-page)]',
            ]"
          >
            <span :style="{ backgroundColor: dotColor(getStatus(sn)) }" class="w-2 h-2 rounded-full shrink-0"></span>
            <span class="text-[11px] text-[var(--text-secondary)] flex-1">{{ nodeName(sn) }}</span>
            <span v-if="hasStdout(getSubNodeKey(node.id, sn))" class="text-[11px] text-[var(--accent-blue)]">▶</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
