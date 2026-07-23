<script setup lang="ts">
import { ref, watch, markRaw, computed, nextTick, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { VueFlow, useVueFlow, type Node, type Edge, MarkerType, Position } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import dagre from 'dagre'
import {
  Check,
  Coin,
  Connection,
  DataAnalysis,
  Document,
  Histogram,
  Tickets,
  VideoPlay,
} from '@element-plus/icons-vue'
import type { PipelineNode, NodeStatus } from '../types'
import PipelineFlowNode from './PipelineFlowNode.vue'
import LoopEdge from './LoopEdge.vue'

const { t, te } = useI18n()
const { setViewport } = useVueFlow()

const props = defineProps<{
  nodes: PipelineNode[]
  nodeStatuses: Record<string, string>
  nodeDurations: Record<string, number | null>
  nodeStartTimes: Record<string, number | null>
  loopRounds: Record<string, { round: number; max_rounds: number }>
  migrateValidateRounds: Record<string, { round: number; max_rounds: number }>
  activeNodeId: string | null
  fullscreen?: boolean
}>()

const emit = defineEmits<{
  (e: 'node-click', nodeId: string): void
}>()

/* ── Helpers ── */

function nodeName(node: PipelineNode | null | undefined): string {
  if (!node?.id) return ''
  const key = `nodeData.${node.id}.name`
  if (te(key)) return t(key)
  return node?.name || node.id
}

function getStatus(node: PipelineNode): NodeStatus {
  if (props.nodeStatuses[node.id]) return props.nodeStatuses[node.id] as NodeStatus
  return node.status
}

function getDuration(node: PipelineNode): number | null {
  if (props.nodeDurations[node.id] != null) return props.nodeDurations[node.id]
  if (node.duration_seconds != null) return node.duration_seconds
  // For in_progress nodes, compute live elapsed time from started_at
  const status = getStatus(node)
  if (status === 'in_progress') {
    // Prefer the WebSocket-provided start time (real-time), fall back to REST data
    const startTime = props.nodeStartTimes[node.id] ?? (node.started_at ? new Date(node.started_at).getTime() : null)
    if (startTime != null && !isNaN(startTime)) {
      return (Date.now() - startTime) / 1000
    }
  }
  return null
}

function getNodeRound(nodeId: string): { round: number; max_rounds: number } | undefined {
  // Runtime broadcasts (loop_round_changed / migrate_validate_round_changed)
  const runtimeRound = props.migrateValidateRounds[nodeId] || props.loopRounds[nodeId]
  if (runtimeRound) return runtimeRound
  // Default badge for loop-capable nodes (loop_back_to set or max_rounds > 1)
  // so the DAG shows R0/N as soon as the node activates, instead of only after
  // the first loop_round_changed message arrives from the backend.
  const node = props.nodes.find((n: any) => n.id === nodeId)
  if (node && (node.loop_back_to || (node.max_rounds && node.max_rounds > 1))) {
    return { round: 0, max_rounds: node.max_rounds || 3 }
  }
  return undefined
}

const iconMap: Record<string, any> = {
  analyze: Histogram,
  migrate: Coin,
  'scope-bind': Check,
  'diff-analyze': Histogram,
  validate: Connection,
  'incremental-migrate': Coin,
  'test-design': Tickets,
  'test-execution': VideoPlay,
  report: Document,
  'figma-baseline': DataAnalysis,
  'compare': Histogram,
  'figma-fetch': DataAnalysis,
  'react-preview': VideoPlay,
  'ui-generate': Coin,
  'build': Connection,
  'fidelity-score': Histogram,
}

const accentMap: Record<string, { key: string; color: string; soft: string; ring: string }> = {
  analyze: { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
  migrate: { key: 'purple', color: '#7d52d9', soft: 'rgba(125,82,217,0.10)', ring: 'rgba(125,82,217,0.18)' },
  'scope-bind': { key: 'green', color: '#25b878', soft: 'rgba(37,184,120,0.10)', ring: 'rgba(37,184,120,0.18)' },
  'diff-analyze': { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
  validate: { key: 'purple', color: '#7d52d9', soft: 'rgba(125,82,217,0.10)', ring: 'rgba(125,82,217,0.18)' },
  'incremental-migrate': { key: 'purple', color: '#7d52d9', soft: 'rgba(125,82,217,0.10)', ring: 'rgba(125,82,217,0.18)' },
  'test-design': { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
  'test-execution': { key: 'cyan', color: '#1aa6b7', soft: 'rgba(26,166,183,0.10)', ring: 'rgba(26,166,183,0.18)' },
  report: { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
  'figma-baseline': { key: 'cyan', color: '#00BCD4', soft: 'rgba(0,188,212,0.10)', ring: 'rgba(0,188,212,0.18)' },
  'compare': { key: 'cyan', color: '#00BCD4', soft: 'rgba(0,188,212,0.10)', ring: 'rgba(0,188,212,0.18)' },
  'figma-fetch': { key: 'cyan', color: '#00BCD4', soft: 'rgba(0,188,212,0.10)', ring: 'rgba(0,188,212,0.18)' },
  'react-preview': { key: 'cyan', color: '#00BCD4', soft: 'rgba(0,188,212,0.10)', ring: 'rgba(0,188,212,0.18)' },
  'ui-generate': { key: 'purple', color: '#7d52d9', soft: 'rgba(125,82,217,0.10)', ring: 'rgba(125,82,217,0.18)' },
  'build': { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
  'fidelity-score': { key: 'green', color: '#25b878', soft: 'rgba(37,184,120,0.10)', ring: 'rgba(37,184,120,0.18)' },
}

const defaultAccent = { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' }

/* ── DAG: build nodes & edges from depends_on ── */

const NODE_WIDTH = 130
const NODE_HEIGHT = 120

const incrementalKmpNodeIds = [
  'scope-bind',
  'diff-analyze',
  'incremental-migrate',
  'validate',
  'test-design',
  'test-execution',
  'report',
]

const legacyIncrementalDependencies: Record<string, string[]> = {
  'scope-bind': [],
  'diff-analyze': ['scope-bind'],
  'incremental-migrate': ['diff-analyze'],
  'validate': ['incremental-migrate'],
  'test-design': ['diff-analyze'],
  'test-execution': ['validate', 'test-design'],
  'report': ['test-execution'],
}

function isLegacyIncrementalGraph(nodes: PipelineNode[]): boolean {
  const nodeIds = new Set(nodes.map(node => node.id))
  const hasIncrementalNodes = incrementalKmpNodeIds.every(id => nodeIds.has(id))
  const hasPersistedTopology = nodes.some(node =>
    Boolean(node.loop_back_to) || Boolean(node.depends_on?.length),
  )
  return hasIncrementalNodes && !hasPersistedTopology
}

function buildGraph(): { nodes: Node[]; edges: Edge[] } {
  const nodeMap = new Map<string, PipelineNode>()
  for (const n of props.nodes) {
    nodeMap.set(n.id, n)
  }

  const edgeList: Edge[] = []
  const useLegacyIncrementalDemo = isLegacyIncrementalGraph(props.nodes)
  const dependenciesFor = (node: PipelineNode) =>
    useLegacyIncrementalDemo
      ? legacyIncrementalDependencies[node.id] || []
      : node.depends_on || []
  const loopBackToFor = (node: PipelineNode) => {
    if (node.loop_back_to) return node.loop_back_to
    if (useLegacyIncrementalDemo && (node.id === 'validate' || node.id === 'report')) {
      return 'incremental-migrate'
    }
    return null
  }
  const hasAnyDeps = props.nodes.some(n => dependenciesFor(n).length > 0)

  function makeEdge(src: string, tgt: string): Edge {
    return {
      id: `e-${src}-${tgt}`,
      source: src,
      target: tgt,
      type: 'default',
      markerEnd: { type: MarkerType.ArrowClosed, color: '#6f7f95' },
      style: { stroke: '#6f7f95', strokeWidth: 2 },
    }
  }

  function makeLoopEdge(src: string, tgt: string, label: string, route: 'top' | 'bottom' | 'self'): Edge {
    const isSelfLoop = src === tgt
    const effectiveRoute = isSelfLoop ? 'self' : route
    return {
      id: `loop-${src}-${tgt}`,
      source: src,
      target: tgt,
      type: 'loop',  // custom edge type
      sourceHandle: effectiveRoute === 'self' ? 'right' : effectiveRoute,
      targetHandle: effectiveRoute === 'self' ? 'top' : effectiveRoute,
      markerEnd: { type: MarkerType.ArrowClosed, color: '#f59e0b' },
      data: { route: effectiveRoute },
      label,
      zIndex: 10,
    } as Edge
  }

  if (hasAnyDeps) {
    for (const n of props.nodes) {
      for (const dep of dependenciesFor(n)) {
        if (nodeMap.has(dep)) {
          // test-design → test-execution: use smoothstep (折线) since they're on different rows
          if (dep === 'test-design' && n.id === 'test-execution') {
            edgeList.push({
              id: `e-${dep}-${n.id}`,
              source: dep,
              target: n.id,
              type: 'smoothstep',
              sourceHandle: 'right',
              targetHandle: 'top',
              markerEnd: { type: MarkerType.ArrowClosed, color: '#6f7f95' },
              style: { stroke: '#6f7f95', strokeWidth: 2 },
              pathOptions: { borderRadius: 8 },
            } as Edge)
          } else if (dep === 'diff-analyze' && n.id === 'test-design') {
            edgeList.push({
              id: `e-${dep}-${n.id}`,
              source: dep,
              target: n.id,
              type: 'smoothstep',
              sourceHandle: 'top',
              targetHandle: 'bottom',
              markerEnd: { type: MarkerType.ArrowClosed, color: '#6f7f95' },
              style: { stroke: '#6f7f95', strokeWidth: 2 },
              pathOptions: { borderRadius: 8 },
            } as Edge)
          } else {
            edgeList.push(makeEdge(dep, n.id))
          }
        }
      }
    }
  } else {
    for (let i = 0; i < props.nodes.length - 1; i++) {
      edgeList.push(makeEdge(props.nodes[i].id, props.nodes[i + 1].id))
    }
  }

  // Add loop-back edges — alternate top/bottom routing to avoid crossing
  const loopLabelFallback: Record<string, string> = {
    'validate': t('pipeline.codeValidationLoopCompact'),
    'report': t('pipeline.testFeedbackLoop'),
    'build': t('pipeline.buildFixLoop'),
    'fidelity-score': t('pipeline.visualFixLoop'),
  }
  let loopIdx = 0
  for (const n of props.nodes) {
    const loopBackTo = loopBackToFor(n)
    if (loopBackTo && nodeMap.has(loopBackTo)) {
      const route = loopIdx % 2 === 0 ? 'top' : 'bottom'
      let label = loopLabelFallback[n.id] || n.loop_label || 'retry'
      if (n.id === 'validate') {
        const migrateValidateRound = getNodeRound(n.id) || getNodeRound(loopBackTo) || {
          round: 0,
          max_rounds: Math.max(3, n.max_rounds || 0, nodeMap.get(loopBackTo)?.max_rounds || 0),
        }
        label = `${label} · ${migrateValidateRound.round}/${migrateValidateRound.max_rounds}`
      } else if (n.id === 'report') {
        const functionalRound = getNodeRound('test-execution') || { round: 0, max_rounds: 3 }
        label = `${label} · ${functionalRound.round}/${functionalRound.max_rounds}`
      }
      edgeList.push(makeLoopEdge(n.id, loopBackTo, label, route))
      loopIdx++
    }
  }

  const flowNodes: Node[] = props.nodes.map(n => {
    const accent = accentMap[n.id] || defaultAccent
    const status = getStatus(n)
    return {
      id: n.id,
      type: 'pipeline',
      position: { x: 0, y: 0 },
      data: {
        pipelineNode: n,
        label: nodeName(n),
        status,
        duration: getDuration(n),
        icon: markRaw(iconMap[n.id] || DataAnalysis),
        accent,
        isActive: props.activeNodeId === n.id,
        loopRounds: getNodeRound(n.id) || null,
      },
      width: NODE_WIDTH,
      height: NODE_HEIGHT,
    }
  })

  return { nodes: flowNodes, edges: edgeList }
}

/* ── Manual layout: main row + test-design below ── */

// Nodes on the main horizontal row (in order) — for KMP incremental migration
const mainRowOrder = [
  'scope-bind',
  'diff-analyze',
  'incremental-migrate',
  'validate',
  'test-execution',
  'report',
]

// Full migration with validation remediation loop (without E2E test nodes)
const fullMigrationOrder = ['analyze', 'migrate', 'validate']

// Test execution scenario node order
const testExecOrder = ['case-exec', 'intelligent-attribution', 'report']

// Fidelity evaluation scenario node order
const fidelityOrder = ['figma-baseline', 'compare', 'report']
// Unique node IDs that only appear in the fidelity scenario (used for detection;
// 'report' is shared with KMP and must NOT be used to detect fidelity).
const fidelityOnlyNodes = ['figma-baseline', 'compare']

// D2C Figma-to-ArkUI scenario node order
// Note: react-preview sits between figma-fetch and ui-generate; if it's missing
// from this list, applyManualLayout() falls back to the branch path and nodes
// are no longer horizontally aligned (the DAG looks "un-flat / tilted").
const d2cFigmaOrder = ['figma-fetch', 'react-preview', 'ui-generate', 'build', 'fidelity-score']
// Unique node IDs that only appear in the D2C Figma scenario (used for detection)
const d2cFigmaOnlyNodes = ['figma-fetch', 'react-preview', 'fidelity-score']

// ArkTS OOM diagnosis scenario node order (7 stages)
const arktsOomOrder = [
  'arkts-oom-stage1',
  'arkts-oom-stage2',
  'arkts-oom-stage3',
  'arkts-oom-stage4',
  'arkts-oom-stage5',
  'arkts-oom-stage6',
  'arkts-oom-stage7',
]
// Unique node IDs that only appear in the ArkTS OOM scenario (used for detection)
const arktsOomOnlyNodes = ['arkts-oom-stage1', 'arkts-oom-stage4', 'arkts-oom-stage7']

function applyManualLayout(nodes: Node[]): Node[] {
  const gapX = 220   // horizontal gap between nodes
  const mainY = 0    // main row Y
  const branchY = -230 // test-design row Y (above all loop edges)

  // Check if this is a test-execution scenario
  const isTestExec = nodes.some(n => n.id === 'case-exec')
  // Check if this is a fidelity evaluation scenario (use unique nodes only)
  const isFidelity = nodes.some(n => fidelityOnlyNodes.includes(n.id))
  const isFullMigration = fullMigrationOrder.every(id => nodes.some(node => node.id === id))
  // Check if this is a D2C Figma-to-ArkUI scenario (use unique nodes only)
  const isD2cFigma = nodes.some(n => d2cFigmaOnlyNodes.includes(n.id))
  // Check if this is an ArkTS OOM diagnosis scenario (use unique nodes only)
  const isArktsOom = nodes.some(n => arktsOomOnlyNodes.includes(n.id))
  const orderList = isTestExec
    ? testExecOrder
    : isFidelity
      ? fidelityOrder
      : isFullMigration
        ? fullMigrationOrder
      : isD2cFigma
        ? d2cFigmaOrder
      : isArktsOom
        ? arktsOomOrder
        : mainRowOrder

  // Check if all nodes are on a single row (no branch nodes)
  const allOnMainRow = nodes.every(n => orderList.includes(n.id))
  if (allOnMainRow) {
    // Center the graph around x=0 with tighter spacing
    const tightGap = nodes.length <= 3 ? 220 : 170
    const count = nodes.length
    const totalWidth = (count - 1) * tightGap
    return nodes.map(node => {
      const mainIdx = orderList.indexOf(node.id)
      const idx = mainIdx !== -1 ? mainIdx : nodes.indexOf(node)
      return { ...node, position: { x: idx * tightGap - totalWidth / 2, y: mainY } }
    })
  }

  const branchNodes = nodes.filter(node => !orderList.includes(node.id))
  return nodes.map(node => {
    const mainIdx = orderList.indexOf(node.id)
    if (mainIdx !== -1) {
      // Main row: place left to right
      return { ...node, position: { x: mainIdx * gapX, y: mainY } }
    }
    // Keep test generation above analysis so its vertical input and upper
    // horizontal output stay clear of both loop-back edges.
    const branchIdx = branchNodes.findIndex(branch => branch.id === node.id)
    return { ...node, position: { x: (1 + branchIdx) * gapX, y: branchY } }
  })
}

function applyDagreLayout(nodes: Node[], edges: Edge[]): Node[] {
  // Fallback: dagre for non-incremental scenarios without depends_on
  const g = new dagre.graphlib.Graph()
  g.setDefaultEdgeLabel(() => ({}))
  g.setGraph({
    rankdir: 'LR',
    nodesep: 60,
    ranksep: 80,
    marginx: 20,
    marginy: 60,
  })

  for (const node of nodes) {
    g.setNode(node.id, { width: NODE_WIDTH, height: NODE_HEIGHT })
  }
  for (const edge of edges) {
    if (!edge.id.startsWith('loop-')) {
      g.setEdge(edge.source, edge.target)
    }
  }

  dagre.layout(g)

  return nodes.map(node => {
    const pos = g.node(node.id)
    return {
      ...node,
      // Force source/target handles to Left/Right for horizontal flow
      sourcePosition: Position.Right,
      targetPosition: Position.Left,
      position: {
        x: pos.x - NODE_WIDTH / 2,
        y: pos.y - NODE_HEIGHT / 2,
      },
    }
  })
}

const flowNodes = ref<Node[]>([])
const flowEdges = ref<Edge[]>([])
const shellRef = ref<HTMLElement | null>(null)
let hasInitialZoom = false
let resizeObserver: ResizeObserver | null = null

function fitLeftCenter() {
  const shell = shellRef.value
  if (!shell || flowNodes.value.length === 0) return

  const padding = 24
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity

  for (const node of flowNodes.value) {
    const width = Number(node.width || NODE_WIDTH)
    const height = Number(node.height || NODE_HEIGHT)
    minX = Math.min(minX, node.position.x)
    minY = Math.min(minY, node.position.y)
    maxX = Math.max(maxX, node.position.x + width)
    maxY = Math.max(maxY, node.position.y + height)
  }

  const flowNodeMap: Record<string, any> = {}
  for (const node of flowNodes.value) flowNodeMap[node.id] = node
  for (const edge of flowEdges.value) {
    if (!String(edge.id).startsWith('loop-')) continue
    const route = (edge.data as { route?: 'top' | 'bottom' | 'self' } | undefined)?.route
    const sourceNode = flowNodeMap[String(edge.source)]
    const targetNode = flowNodeMap[String(edge.target)]
    if (!sourceNode || !targetNode) continue
    const endpointTop = Math.min(sourceNode.position.y, targetNode.position.y)
    const endpointBottom = Math.max(
      sourceNode.position.y + Number(sourceNode.height || NODE_HEIGHT),
      targetNode.position.y + Number(targetNode.height || NODE_HEIGHT),
    )
    if (route === 'top') minY = Math.min(minY, endpointTop - 85)
    if (route === 'bottom') maxY = Math.max(maxY, endpointBottom + 85)
    if (route === 'self') {
      // 自环圆以右上角为圆心（半径 15）+ 标签在节点上方 40px
      maxX += 20
      minY -= 60
    }
  }

  const graphWidth = Math.max(1, maxX - minX)
  const graphHeight = Math.max(1, maxY - minY)
  const availableWidth = Math.max(1, shell.clientWidth - padding * 2)
  const availableHeight = Math.max(1, shell.clientHeight - padding * 2)
  const options = fitViewOptions.value
  const minZoom = options.minZoom ?? 0.2
  const maxZoom = options.maxZoom ?? 1.5
  const zoom = Math.max(minZoom, Math.min(maxZoom, availableWidth / graphWidth, availableHeight / graphHeight))

  // Loop bounds make a horizontal pipeline look taller than its cards. Determine
  // row count from node positions so fit-view does not apply the branched-layout
  // zoom and accidentally clip the loop label or the first card.
  let firstRowY: number | undefined
  let isSingleRow = true
  for (const node of flowNodes.value) {
    const rowY = Number(node.position.y)
    if (firstRowY == null) {
      firstRowY = rowY
    } else if (rowY !== firstRowY) {
      isSingleRow = false
      break
    }
  }
  const viewportZoom = isSingleRow ? zoom : Math.min(maxZoom, zoom * 1.15)
  const centeredX = (shell.clientWidth - graphWidth * viewportZoom) / 2 - minX * viewportZoom
  const centeredY = Math.max(
    padding,
    (shell.clientHeight - graphHeight * viewportZoom) / 2,
  ) - minY * viewportZoom

  setViewport({
    x: centeredX,
    y: centeredY,
    zoom: viewportZoom,
  })
}

function scheduleFitView(delay = 50) {
  nextTick(() => {
    setTimeout(() => {
      fitLeftCenter()
    }, delay)
  })
}

function refreshGraph() {
  const { nodes, edges } = buildGraph()
  // Use manual layout for DAG with depends_on, dagre fallback for simple serial
  const hasDisplayTopology = props.nodes.some(n => n.depends_on && n.depends_on.length > 0)
    || isLegacyIncrementalGraph(props.nodes)
  flowNodes.value = hasDisplayTopology ? applyManualLayout(nodes) : applyDagreLayout(nodes, edges)
  flowEdges.value = edges

  // Apply initial zoom on first render — don't override user zoom afterwards
  if (!hasInitialZoom) {
    hasInitialZoom = true
    scheduleFitView()
  }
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

watch(
  () => [props.nodes, props.nodeStatuses, props.nodeDurations, props.nodeStartTimes, props.loopRounds, props.migrateValidateRounds, props.activeNodeId, tick.value],
  refreshGraph,
  { deep: true, immediate: true },
)

/* ── Custom node type ── */
const nodeTypes: Record<string, any> = {
  pipeline: markRaw(PipelineFlowNode),
}

const edgeTypes: Record<string, any> = {
  loop: markRaw(LoopEdge),
}

function onNodeClick(params: { node: Node }) {
  emit('node-click', params.node.id)
}

/* ── Fit-view options: consistent node size across scenarios ── */
const fitViewOptions = computed(() =>
  props.fullscreen
    ? { padding: 0.12, maxZoom: 1.2, minZoom: 0.35 }
    : { padding: 0.15, maxZoom: 0.85, minZoom: 0.45 }
)

onMounted(() => {
  resizeObserver = new ResizeObserver(() => {
    scheduleFitView(80)
  })
  if (shellRef.value) resizeObserver.observe(shellRef.value)
})

onUnmounted(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
})
</script>

<template>
  <div ref="shellRef" class="pipeline-flow-shell" :class="{ 'is-fullscreen': fullscreen }">
    <VueFlow
      :nodes="flowNodes"
      :edges="flowEdges"
      :node-types="nodeTypes"
      :edge-types="edgeTypes"
      :nodes-draggable="false"
      :nodes-connectable="false"
      :elements-selectable="true"
      :pan-on-drag="true"
      :zoom-on-scroll="true"
      :zoom-on-double-click="false"
      @node-click="onNodeClick"
    >
      <Background :gap="12" :size="1" pattern-color="#e0e0e0" />
      <Controls :show-interactive="false" />
    </VueFlow>
  </div>
</template>

<style scoped>
.pipeline-flow-shell {
  width: 100%;
  height: 300px;
  min-height: 200px;
}

.pipeline-flow-shell.is-fullscreen {
  width: 100%;
  height: 100%;
  min-height: 0;
}

.pipeline-flow-shell :deep(.vue-flow) {
  background: transparent;
}

.pipeline-flow-shell :deep(.vue-flow__node) {
  width: 130px;
}

.pipeline-flow-shell :deep(.vue-flow__edge-path) {
  stroke-width: 2;
}

.pipeline-flow-shell :deep(.vue-flow__edge.selected .vue-flow__edge-path) {
  stroke: var(--accent-blue);
  stroke-width: 3;
}

.pipeline-flow-shell :deep(.vue-flow__node.selected) {
  box-shadow: none;
}
</style>
