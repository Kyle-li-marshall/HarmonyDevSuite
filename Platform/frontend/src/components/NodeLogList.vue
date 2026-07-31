<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { PipelineNode, NodeStatus } from '../types'

interface RemediationStateInfo {
  controller_node_id: string
  back_to_node_id: string
  round: number
  max_rounds: number
  verdict: string | null
  status: string
  outcome: string | null
  feedback_path: string | null
}

const { t } = useI18n()

const props = defineProps<{
  nodes: PipelineNode[]
  nodeStatuses: Record<string, string>
  nodeDurations: Record<string, number | null>
  remediationStates: Record<string, RemediationStateInfo>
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
    in_progress: 'var(--accent-cyan)', ready: 'var(--accent-cyan)',
    completed: 'var(--accent-green)', succeeded: 'var(--accent-green)',
    failed: 'var(--accent-red)', blocked: 'var(--accent-red)',
    skipped: 'var(--text-muted)', pending: 'var(--text-muted)',
    created: 'var(--accent-orange)',
    interrupted: 'var(--accent-orange)',
  }
  return map[status] || 'var(--text-muted)'
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return ''
  if (seconds < 60) return `${Math.round(seconds)}s`
  return `${Math.round(seconds / 60)}m`
}

function hasStdout(nodeId: string): boolean {
  const s = props.nodeStatuses[nodeId]
  return s === 'in_progress' || s === 'completed' || s === 'succeeded' || s === 'ready'
}

function getDuration(node: PipelineNode): number | null {
  if (props.nodeDurations[node.id] != null) return props.nodeDurations[node.id]
  return node.duration_seconds
}

function getNodeRound(nodeId: string): { round: number; max_rounds: number } | undefined {
  for (const state of Object.values(props.remediationStates)) {
    if (state.controller_node_id === nodeId || state.back_to_node_id === nodeId) {
      return { round: state.round, max_rounds: state.max_rounds }
    }
  }
  const node = props.nodes.find((n: any) => n.id === nodeId)
  if (node?.remediation) {
    return { round: 1, max_rounds: node.remediation.max_rounds }
  }
  return undefined
}
</script>

<template>
  <div class="overflow-auto h-full">
    <div class="px-4 py-2 text-[11px] font-semibold text-[var(--text-muted)] uppercase tracking-wider border-b border-[var(--border-subtle)]">{{ t('pipeline.nodeList') }}</div>
    <div v-for="node in nodes" :key="node.id" class="px-3">
      <div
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
    </div>
  </div>
</template>
