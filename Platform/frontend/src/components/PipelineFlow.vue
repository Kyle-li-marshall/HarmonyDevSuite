<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  Check,
  CloseBold,
  Coin,
  Connection,
  DataAnalysis,
  Document,
  Histogram,
  Loading,
  Minus,
  Tickets,
  VideoPlay,
} from '@element-plus/icons-vue'
import type { PipelineNode, NodeStatus } from '../types'

const { t } = useI18n()

function nodeName(node: PipelineNode | null | undefined): string {
  if (!node?.id) return node?.name || ''
  return t(`nodeData.${node.id}.name`, node.name || '')
}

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
    in_progress: { bg: 'rgba(22,119,255,0.08)', border: 'var(--accent-blue)', color: 'var(--accent-blue)' },
    completed: { bg: 'rgba(52,199,89,0.08)', border: 'var(--accent-green)', color: 'var(--accent-green)' },
    failed: { bg: 'rgba(239,68,68,0.08)', border: 'var(--accent-red)', color: 'var(--accent-red)' },
    skipped: { bg: 'rgba(160,166,180,0.06)', border: 'var(--border-card)', color: 'var(--text-muted)' },
    pending: { bg: 'rgba(160,166,180,0.06)', border: 'var(--border-card)', color: 'var(--text-muted)' },
    created: { bg: 'rgba(249,115,22,0.08)', border: 'var(--accent-orange)', color: 'var(--accent-orange)' },
  }
  return map[status] || { bg: 'rgba(160,166,180,0.06)', border: 'var(--border-card)', color: 'var(--text-muted)' }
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

function getDuration(node: PipelineNode): number | null {
  if (props.nodeDurations[node.id] != null) return props.nodeDurations[node.id]
  return node.duration_seconds
}

function getSubNodeKey(parentId: string, subNode: PipelineNode): string {
  const lr = props.loopRounds[parentId]
  if (lr) return `${parentId}_round${lr.round}_${subNode.id}`
  return subNode.id
}

const iconMap: Record<string, any> = {
  'scope-bind': Check,
  'diff-analyze': Histogram,
  validate: Connection,
  'incremental-migrate': Coin,
  'test-design': Tickets,
  'test-execution': VideoPlay,
  report: Document,
}

const accentMap: Record<string, { key: string; color: string; soft: string; ring: string }> = {
  'scope-bind': { key: 'green', color: '#25b878', soft: 'rgba(37,184,120,0.10)', ring: 'rgba(37,184,120,0.18)' },
  'diff-analyze': { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
  validate: { key: 'purple', color: '#7d52d9', soft: 'rgba(125,82,217,0.10)', ring: 'rgba(125,82,217,0.18)' },
  'incremental-migrate': { key: 'purple', color: '#7d52d9', soft: 'rgba(125,82,217,0.10)', ring: 'rgba(125,82,217,0.18)' },
  'test-design': { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
  'test-execution': { key: 'cyan', color: '#1aa6b7', soft: 'rgba(26,166,183,0.10)', ring: 'rgba(26,166,183,0.18)' },
  report: { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
}

const defaultAccent = { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' }

const displayNodes = computed(() => props.nodes.map((node, index) => {
  const accent = accentMap[node.id] || defaultAccent
  return {
    node,
    index,
    status: getStatus(node),
    duration: getDuration(node),
    icon: iconMap[node.id] || DataAnalysis,
    accent,
  }
}))

const hasValidationLoop = computed(() => props.nodes.some(node => node.id === 'validate' || node.id === 'incremental-migrate'))
const hasTestLoop = computed(() => props.nodes.some(node => node.id === 'diff-analyze' || node.id === 'test-execution'))
</script>

<template>
  <div class="pipeline-flow-shell">
    <div class="flow-canvas">
      <div v-if="hasValidationLoop" class="agent-loop agent-loop-code">
        <span>代码验证循环（Agent Loop）</span>
      </div>

      <div class="node-row">
        <template v-for="item in displayNodes" :key="item.node.id">
          <button
            class="flow-node"
            :class="[
              `flow-node-${item.accent.key}`,
              `is-${item.status}`,
              activeNodeId === item.node.id ? 'is-active' : '',
            ]"
            :style="{
              '--node-color': item.accent.color,
              '--node-soft': item.accent.soft,
              '--node-ring': item.accent.ring,
              '--status-color': nodeStyle(item.status).color,
            }"
            @click="emit('node-click', item.node.id)"
          >
            <span class="node-index">{{ item.index + 1 }}</span>
            <span class="node-icon-wrap">
              <el-icon class="node-main-icon">
                <component :is="item.icon" />
              </el-icon>
            </span>
            <span class="node-title">{{ nodeName(item.node) }}</span>
            <span class="node-status">
              <el-icon class="node-status-icon" :class="{ 'animate-spin': item.status === 'in_progress' }">
                <component :is="getStatusIcon(item.status)" />
              </el-icon>
              <span>{{ statusText(item.status as NodeStatus) }}</span>
              <span v-if="item.duration">{{ formatDuration(item.duration) }}</span>
              <span v-if="loopRounds[item.node.id]">R{{ loopRounds[item.node.id].round }}/{{ loopRounds[item.node.id].max_rounds }}</span>
            </span>
            <span v-if="item.node.sub_nodes?.length" class="sub-node-strip">
              <span
                v-for="sn in item.node.sub_nodes"
                :key="getSubNodeKey(item.node.id, sn)"
                class="sub-node-dot"
                :style="{
                  backgroundColor: nodeStyle(getStatus(sn)).bg,
                  borderColor: nodeStyle(getStatus(sn)).border,
                  color: nodeStyle(getStatus(sn)).color,
                }"
                :title="nodeName(sn)"
              >
                <el-icon>
                  <component :is="getStatusIcon(getStatus(sn))" />
                </el-icon>
              </span>
            </span>
          </button>

          <div v-if="item.index < displayNodes.length - 1" class="flow-arrow" aria-hidden="true">
            <svg viewBox="0 0 38 18">
              <path d="M2 9H31M24 3L31 9L24 15" />
            </svg>
          </div>
        </template>
      </div>

      <div v-if="hasTestLoop" class="loop-feedback loop-feedback-test">
        <span class="test-loop-title">{{ t('pipeline.testFeedbackLoop') }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.pipeline-flow-shell {
  width: 100%;
  overflow-x: auto;
  padding: 4px 0;
}

.flow-canvas {
  position: relative;
  min-width: 980px;
  padding: 46px 8px 46px;
}

.node-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.flow-node {
  position: relative;
  flex: 0 0 112px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  width: 112px;
  min-height: 108px;
  padding: 8px 9px;
  border: 1px solid color-mix(in srgb, var(--node-color) 44%, white);
  border-radius: 8px;
  background:
    radial-gradient(circle at 68% 7%, var(--node-ring), transparent 38%),
    linear-gradient(145deg, rgba(255,255,255,0.98), var(--node-soft));
  box-shadow: 0 10px 24px rgba(30, 50, 90, 0.07);
  color: var(--text-primary);
  cursor: pointer;
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
  text-align: center;
}

.flow-node:hover,
.flow-node.is-active {
  transform: translateY(-3px);
  border-color: var(--node-color);
  box-shadow: 0 14px 30px rgba(30, 50, 90, 0.12);
}

.node-index {
  position: absolute;
  top: 10px;
  left: 10px;
  color: var(--node-color);
  font-size: 14px;
  font-weight: 800;
  line-height: 1;
}

.node-icon-wrap {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  margin-top: 13px;
  border-radius: 50%;
  background: var(--node-color);
  color: #fff;
  box-shadow: 0 6px 14px color-mix(in srgb, var(--node-color) 32%, transparent);
}

.node-main-icon {
  font-size: 18px;
}

.node-title {
  display: block;
  min-height: 32px;
  margin-top: 8px;
  color: color-mix(in srgb, var(--node-color) 68%, #14213d);
  font-size: 12.5px;
  font-weight: 800;
  line-height: 1.35;
}

.node-status {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-height: 18px;
  margin-top: auto;
  color: var(--status-color);
  font-size: 10.5px;
  font-weight: 650;
}

.node-status-icon {
  font-size: 14px;
}

.sub-node-strip {
  display: flex;
  justify-content: center;
  gap: 5px;
  margin-top: 8px;
}

.sub-node-dot {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border: 1px solid;
  border-radius: 6px;
  font-size: 13px;
}

.flow-arrow {
  flex: 0 0 18px;
  color: #6f7f95;
}

.flow-arrow svg {
  display: block;
  width: 18px;
  height: 14px;
}

.flow-arrow path {
  fill: none;
  stroke: currentColor;
  stroke-width: 2.4;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.agent-loop {
  position: absolute;
  left: 348px;
  top: 16px;
  width: 142px;
  height: 24px;
  border: 2px dashed #7d52d9;
  border-bottom: 0;
  border-radius: 12px 12px 0 0;
  color: #7d52d9;
  font-size: 12px;
  font-weight: 800;
  text-align: center;
}

.agent-loop span {
  position: relative;
  top: -20px;
  display: inline-block;
  padding: 0 12px;
  background: #transparent;
  line-height: 1.2;
  white-space: nowrap;
}

.agent-loop::before {
  position: absolute;
  bottom: -4px;
  width: 12px;
  height: 12px;
  border-right: 2px solid #7d52d9;
  border-bottom: 2px solid #7d52d9;
  content: "";
}

.agent-loop::before {
  left: -6.5px;
  transform: rotate(45deg);
}


.loop-feedback {
  position: absolute;
  pointer-events: none;
  font-weight: 800;
}

.loop-feedback-test {
  left: 348px;
  top: 170px;
  width: 566px;
  height: 33px;
  border: 2px solid #25b878;
  border-top: 0;
  border-radius: 0 0 10px 10px;
  color: #25b878;
  text-align: center;
}

.loop-feedback-test::before {
  position: absolute;
  top: -2px;
  width: 11px;
  height: 11px;
  border-left: 2px solid #25b878;
  border-top: 2px solid #25b878;
  content: "";
}

.loop-feedback-test::before {
  left: -6.6px;
  transform: rotate(45deg);
}


.loop-feedback-test span {
  display: block;
}

.test-loop-title {
  margin-top: 8px;
  font-size: 12.5px;
}
</style>
