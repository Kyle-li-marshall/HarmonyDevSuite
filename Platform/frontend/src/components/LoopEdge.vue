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
  const r = 8 // border radius for corners

  if (route === 'top') {
    // 折线：从源顶部出，向上，水平，再向下到目标顶部
    const offset = 46
    const midY = Math.min(srcY, tgtY) - offset
    // path: M src → up → left/right → down → tgt
    const path = [
      `M ${srcX},${srcY}`,
      `L ${srcX},${midY + r}`,
      `Q ${srcX},${midY} ${srcX + (srcX < tgtX ? r : -r)},${midY}`,
      `L ${tgtX - (srcX < tgtX ? r : -r)},${midY}`,
      `Q ${tgtX},${midY} ${tgtX},${midY + r}`,
      `L ${tgtX},${tgtY}`,
    ].join(' ')
    return path
  } else {
    // 折线：从源底部出，向下，向左，再向上到目标底部（绕过中间节点）
    const offset = 45
    const midY = Math.max(srcY, tgtY) + offset
    const path = [
      `M ${srcX},${srcY}`,
      `L ${srcX},${midY - r}`,
      `Q ${srcX},${midY} ${srcX - r},${midY}`,
      `L ${tgtX + r},${midY}`,
      `Q ${tgtX},${midY} ${tgtX},${midY - r}`,
      `L ${tgtX},${tgtY}`,
    ].join(' ')
    return path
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
      ? Math.min(props.sourceY, props.targetY) - 60
      : Math.max(props.sourceY, props.targetY) + 65
  return { x: midX, y: midY }
})

const labelWidth = computed(() => {
  const estimatedTextWidth = Array.from(String(props.label || '')).reduce(
    (width, character) => width + (character.charCodeAt(0) > 255 ? 11 : 6.5),
    0,
  )
  return Math.max(104, Math.min(220, estimatedTextWidth + 24))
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
      :x="labelPos.x - labelWidth / 2"
      :y="labelPos.y - 11"
      :width="labelWidth"
      height="22"
      rx="6"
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
