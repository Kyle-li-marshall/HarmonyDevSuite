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
  Grid,
  Histogram,
  Tickets,
  VideoPlay,
} from '@element-plus/icons-vue'
import type { PipelineNode, NodeStatus } from '../types'
import {
  displayDependencies,
  isLegacyIncrementalGraph,
} from '../features/tasks/pipelineTopology'
import PipelineFlowNode from './PipelineFlowNode.vue'
import LoopEdge from './LoopEdge.vue'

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

const { t, te } = useI18n()
const { setViewport } = useVueFlow()

const props = defineProps<{
  nodes: PipelineNode[]
  nodeStatuses: Record<string, string>
  nodeDurations: Record<string, number | null>
  remediationStates: Record<string, RemediationStateInfo>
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
  'layout-eval': Grid,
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
  'layout-eval': { key: 'blue', color: '#3B82F6', soft: 'rgba(59,130,246,0.10)', ring: 'rgba(59,130,246,0.18)' },
}

const defaultAccent = { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' }

/* ── DAG: build nodes & edges from depends_on ── */

const NODE_WIDTH = 130
const NODE_HEIGHT = 120

function buildGraph(): { nodes: Node[]; edges: Edge[] } {
  const nodeMap = new Map<string, PipelineNode>()
  for (const n of props.nodes) {
    nodeMap.set(n.id, n)
  }

  const edgeList: Edge[] = []
  const useLegacyIncrementalDemo = isLegacyIncrementalGraph(props.nodes)
  const dependenciesFor = (node: PipelineNode) =>
    displayDependencies(node, useLegacyIncrementalDemo)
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

  // Add remediation back-edges — alternate top/bottom routing to avoid crossing.
  let loopIdx = 0
  for (const n of props.nodes) {
    const backTo = n.remediation?.back_to
    if (!backTo || !nodeMap.has(backTo)) continue
    const route = loopIdx % 2 === 0 ? 'top' : 'bottom'
    const round = getNodeRound(n.id) || { round: 1, max_rounds: n.remediation?.max_rounds || 1 }
    const labelBase = n.remediation?.label || t('pipeline.codeValidationLoopCompact')
    const label = `${labelBase} · ${round.round}/${round.max_rounds}`
    edgeList.push(makeLoopEdge(n.id, backTo, label, route))
    loopIdx++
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

const mainRowOrder = [
  'scope-bind',
  'diff-analyze',
  'incremental-migrate',
  'validate',
  'test-execution',
  'report',
]

function applyManualLayout(nodes: Node[]): Node[] {
  const gapX = 220
  const mainY = 0
  const branchY = -230

  const orderList = mainRowOrder
  const allOnMainRow = nodes.every(n => orderList.includes(n.id))
  if (allOnMainRow) {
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
      return { ...node, position: { x: mainIdx * gapX, y: mainY } }
    }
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
  const usesKnownManualLayout = isLegacyIncrementalGraph(props.nodes)
    || mainRowOrder.every(id => props.nodes.some(n => n.id === id))
  flowNodes.value = usesKnownManualLayout
    ? applyManualLayout(nodes)
    : applyDagreLayout(nodes, edges)
  flowEdges.value = edges

  if (!hasInitialZoom) {
    hasInitialZoom = true
    scheduleFitView()
  }
}

watch(
  () => [props.nodes, props.nodeStatuses, props.nodeDurations, props.remediationStates, props.activeNodeId],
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
