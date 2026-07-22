<script setup lang="ts">
import {
  Check,
  CloseBold,
  DataAnalysis,
  Loading,
  Minus,
} from '@element-plus/icons-vue'
import { Handle, Position } from '@vue-flow/core'
import { useI18n } from 'vue-i18n'
import type { PipelineNode, NodeStatus } from '../types'

const { t, te } = useI18n()

const props = defineProps<{
  data: {
    pipelineNode: PipelineNode
    label: string
    status: NodeStatus
    duration: number | null
    icon: any
    accent: { key: string; color: string; soft: string; ring: string }
    isActive: boolean
    loopRounds: { round: number; max_rounds: number } | null
  }
}>()

const emit = defineEmits<{
  (e: 'click'): void
}>()

function statusText(status: NodeStatus): string {
  const map: Record<string, string> = {
    completed: t('pipeline.completed'),
    in_progress: t('pipeline.running'),
    failed: t('pipeline.failed'),
    skipped: t('pipeline.cancelled'),
    pending: t('pipeline.created'),
    created: t('pipeline.created'),
  }
  return map[status] || status
}

function getStatusColor(status: NodeStatus): string {
  const map: Record<string, string> = {
    in_progress: 'var(--accent-blue)',
    completed: 'var(--accent-green)',
    failed: 'var(--accent-red)',
    skipped: 'var(--text-muted)',
    pending: 'var(--text-muted)',
    created: 'var(--accent-orange)',
  }
  return map[status] || 'var(--text-muted)'
}

function getStatusIcon(status: NodeStatus) {
  const map: Record<string, any> = {
    completed: Check,
    failed: CloseBold,
    in_progress: Loading,
    skipped: Minus,
    pending: Minus,
    created: Minus,
  }
  return map[status] || Minus
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return ''
  if (seconds < 60) return `${Math.round(seconds)}s`
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`
  return `${Math.floor(seconds / 3600)}h${Math.round((seconds % 3600) / 60)}m`
}

function nodeName(node: PipelineNode | null | undefined): string {
  if (!node?.id) return ''
  const key = `nodeData.${node.id}.name`
  if (te(key)) return t(key)
  return node?.name || node.id
}

function getSubNodeKey(parentId: string, subNode: PipelineNode): string {
  const lr = props.data.loopRounds
  if (lr) return `${parentId}_round${lr.round}_${subNode.id}`
  return `${parentId}_${subNode.id}`
}

function getStatus(node: PipelineNode): NodeStatus {
  return node.status
}
</script>

<template>
  <div
    class="pf-node"
    :class="[
      `pf-${data.accent.key}`,
      `is-${data.status}`,
      { 'pf-active': data.isActive },
    ]"
    :style="{
      '--node-color': data.accent.color,
      '--node-soft': data.accent.soft,
      '--node-ring': data.accent.ring,
      '--status-color': getStatusColor(data.status),
    }"
    @click="emit('click')"
  >
    <!-- Target handle (left side, incoming) -->
    <Handle id="left" type="target" :position="Position.Left" class="pf-handle pf-handle-left" />

    <!-- Top handle (for loop-back edges) -->
    <Handle id="top" type="target" :position="Position.Top" class="pf-handle pf-handle-top" />

    <!-- Bottom handle (for loop-back edges going below) -->
    <Handle id="bottom" type="target" :position="Position.Bottom" class="pf-handle pf-handle-bottom" />

    <!-- Loop round badge (top-right corner, absolute so it doesn't
         push status row content and cause wrapping) -->
    <span
      v-if="data.loopRounds && !['incremental-migrate', 'validate'].includes(data.pipelineNode.id)"
      class="pf-loop-badge"
      :title="`Round ${data.loopRounds.round}/${data.loopRounds.max_rounds}`"
    >R{{ data.loopRounds.round }}/{{ data.loopRounds.max_rounds }}</span>

    <span class="pf-icon-wrap">
      <el-icon class="pf-main-icon">
        <component :is="data.icon || DataAnalysis" />
      </el-icon>
    </span>
    <span class="pf-title">{{ data.label }}</span>
    <span class="pf-status">
      <el-icon class="pf-status-icon" :class="{ 'animate-spin': data.status === 'in_progress' }">
        <component :is="getStatusIcon(data.status)" />
      </el-icon>
      <span>{{ statusText(data.status) }}</span>
      <span v-if="data.duration">{{ formatDuration(data.duration) }}</span>
    </span>
    <span v-if="data.pipelineNode.sub_nodes?.length" class="pf-sub-strip">
      <span
        v-for="sn in data.pipelineNode.sub_nodes"
        :key="getSubNodeKey(data.pipelineNode.id, sn)"
        class="pf-sub-dot"
        :title="nodeName(sn)"
      >
        <el-icon>
          <component :is="getStatusIcon(getStatus(sn))" />
        </el-icon>
      </span>
    </span>

    <!-- Source handle (right side, outgoing) -->
    <Handle id="right" type="source" :position="Position.Right" class="pf-handle pf-handle-right" />

    <!-- Top source handle (for loop-back edges outgoing from top) -->
    <Handle id="top" type="source" :position="Position.Top" class="pf-handle pf-handle-top" />

    <!-- Bottom source handle (for loop-back edges outgoing from bottom) -->
    <Handle id="bottom" type="source" :position="Position.Bottom" class="pf-handle pf-handle-bottom" />
  </div>
</template>

<style scoped>
/* ── Handle: invisible but functional ── */
.pf-handle {
  width: 6px;
  height: 6px;
  background: transparent;
  border: none;
  opacity: 0;
}

.pf-handle-left {
  left: -3px;
}

.pf-handle-right {
  right: -3px;
}

.pf-handle-top {
  top: -3px;
  left: 50%;
  transform: translateX(-50%);
}

.pf-handle-bottom {
  bottom: -3px;
  left: 50%;
  transform: translateX(-50%);
}

.pf-node {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  position: relative;  /* anchor for the absolute loop badge */
  width: 130px;
  height: 120px;
  box-sizing: border-box;
  padding: 8px 9px;
  border: 1px solid color-mix(in srgb, var(--node-color) 44%, white);
  border-radius: 8px;
  background:
    radial-gradient(circle at 68% 7%, var(--node-ring), transparent 38%),
    linear-gradient(145deg, rgba(255, 255, 255, 0.98), var(--node-soft));
  box-shadow: 0 10px 24px rgba(30, 50, 90, 0.07);
  color: var(--text-primary);
  cursor: pointer;
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
  text-align: center;
  overflow: hidden;
}

/* Loop round badge: top-right corner, taken out of flow so it
   never pushes/wraps the status row. Compact pill style. */
.pf-loop-badge {
  position: absolute;
  top: 4px;
  right: 4px;
  min-width: 24px;
  height: 16px;
  padding: 0 4px;
  border-radius: 8px;
  background: color-mix(in srgb, var(--node-color) 14%, white);
  color: color-mix(in srgb, var(--node-color) 78%, #14213d);
  font-size: 9.5px;
  font-weight: 700;
  line-height: 16px;
  text-align: center;
  letter-spacing: 0.2px;
  border: 1px solid color-mix(in srgb, var(--node-color) 32%, white);
  pointer-events: none;
  z-index: 4;
}

.pf-node:hover,
.pf-node.pf-active {
  transform: translateY(0);
  border-color: var(--node-color);
  box-shadow: 0 14px 30px rgba(30, 50, 90, 0.12);
}

.pf-node.is-in_progress {
  border-color: var(--node-color);
  animation: pf-node-breathe 1.8s ease-in-out infinite;
}

.pf-node.is-in_progress .pf-icon-wrap {
  animation: pf-icon-pulse 1.8s ease-in-out infinite;
}

@keyframes pf-node-breathe {
  0%,
  100% {
    filter: brightness(1);
    box-shadow:
      0 10px 24px rgba(30, 50, 90, 0.08),
      0 0 0 0 color-mix(in srgb, var(--node-color) 0%, transparent);
  }

  50% {
    filter: brightness(1.035);
    box-shadow:
      0 16px 34px rgba(30, 50, 90, 0.16),
      0 0 0 10px color-mix(in srgb, var(--node-color) 30%, transparent);
  }
}

@keyframes pf-icon-pulse {
  0%,
  100% {
    transform: scale(1);
    box-shadow: 0 6px 14px color-mix(in srgb, var(--node-color) 32%, transparent);
  }

  50% {
    transform: scale(1.08);
    box-shadow: 0 7px 18px color-mix(in srgb, var(--node-color) 58%, transparent);
  }
}

@media (prefers-reduced-motion: reduce) {
  .pf-node.is-in_progress {
    animation: none;
    box-shadow:
      0 12px 26px rgba(30, 50, 90, 0.10),
      0 0 0 4px color-mix(in srgb, var(--node-color) 14%, transparent);
  }

  .pf-node.is-in_progress .pf-icon-wrap {
    animation: none;
  }
}

.pf-icon-wrap {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  margin-top: 6px;
  border-radius: 50%;
  background: var(--node-color);
  color: #fff;
  box-shadow: 0 6px 14px color-mix(in srgb, var(--node-color) 32%, transparent);
}

.pf-main-icon {
  font-size: 20px;
}

.pf-title {
  display: block;
  min-height: 32px;
  margin-top: 6px;
  color: color-mix(in srgb, var(--node-color) 68%, #14213d);
  font-size: 14.5px;
  font-weight: 800;
  line-height: 1.35;
}

.pf-status {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-height: 18px;
  margin-top: auto;
  color: var(--status-color);
  font-size: 12.5px;
  font-weight: 650;
}

.pf-status-icon {
  font-size: 16px;
}

.pf-sub-strip {
  display: flex;
  justify-content: center;
  gap: 5px;
  margin-top: 6px;
}

.pf-sub-dot {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border: 1px solid var(--text-muted);
  border-radius: 6px;
  font-size: 15px;
  color: var(--text-muted);
}
</style>
