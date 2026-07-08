<script setup lang="ts">
import { computed } from 'vue'
import { type EdgeProps } from '@vue-flow/core'
import { Position } from '@vue-flow/core'

const props = defineProps<EdgeProps & {
  data?: { route?: 'top' | 'bottom' }
}>()

interface XY { x: number; y: number }

/**
 * Build a custom SVG path for loop-back edges.
 * - top route: small arc above the source→target span
 * - bottom route: large arc below, sweeping under intermediate nodes
 */
function buildLoopPath(
  srcPos: XY, srcSide: Position,
  tgtPos: XY, tgtSide: Position,
  route: 'top' | 'bottom',
): string {
  const srcX = srcPos.x
  const srcY = srcPos.y
  const tgtX = tgtPos.x
  const tgtY = tgtPos.y

  // Horizontal distance between source and target
  const dx = tgtX - srcX
  const isTop = route === 'top'

  if (isTop) {
    // Small arc above: curve up gently
    const arcHeight = 80
    const cp1x = srcX + dx * 0.15
    const cp1y = srcY - arcHeight
    const cp2x = tgtX - dx * 0.15
    const cp2y = tgtY - arcHeight
    return `M ${srcX},${srcY} C ${cp1x},${cp1y} ${cp2x},${cp2y} ${tgtX},${tgtY}`
  } else {
    // Large arc below: pull both control points far left so the curve
    // sweeps wide to the left, bypassing test-design in the middle
    const bypassDepth = 200
    const cp1x = srcX - 120         // moderate left bypass
    const cp1y = srcY + bypassDepth
    const cp2x = tgtX - 120         // moderate left at return side
    const cp2y = tgtY + bypassDepth
    return `M ${srcX},${srcY} C ${cp1x},${cp1y} ${cp2x},${cp2y} ${tgtX},${tgtY}`
  }
}

const edgePath = computed(() => {
  if (!props.sourceX || !props.targetX) return ''
  const route = props.data?.route || 'top'
  return buildLoopPath(
    { x: props.sourceX, y: props.sourceY },
    props.sourcePosition || Position.Top,
    { x: props.targetX, y: props.targetY },
    props.targetPosition || Position.Top,
    route,
  )
})

const labelPos = computed(() => {
  if (!props.sourceX || !props.targetX) return { x: 0, y: 0 }
  const route = props.data?.route || 'top'
  const midX = (props.sourceX + props.targetX) / 2
  const midY = route === 'top'
    ? Math.min(props.sourceY, props.targetY) - 50
    : Math.max(props.sourceY, props.targetY) + 70
  return { x: midX, y: midY }
})
</script>

<template>
  <path
    :d="edgePath"
    fill="none"
    stroke="#f59e0b"
    :stroke-width="2"
    stroke-dasharray="6 4"
    :marker-end="props.markerEnd"
    class="loop-edge-path"
  />
  <g v-if="props.label">
    <rect
      :x="labelPos.x - 70"
      :y="labelPos.y - 10"
      width="140"
      height="20"
      rx="4"
      fill="#fffbeb"
      stroke="#f59e0b"
      stroke-width="0.5"
      stroke-opacity="0.4"
    />
    <text
      :x="labelPos.x"
      :y="labelPos.y + 4"
      text-anchor="middle"
      fill="#f59e0b"
      font-size="11"
      font-weight="700"
    >
      {{ props.label }}
    </text>
  </g>
</template>

<style scoped>
.loop-edge-path {
  z-index: 10;
}
</style>
