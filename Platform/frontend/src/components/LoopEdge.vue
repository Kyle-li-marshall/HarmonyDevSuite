<script setup lang="ts">
import { computed } from 'vue'
import { type EdgeProps } from '@vue-flow/core'
import { Position } from '@vue-flow/core'

const props = defineProps<EdgeProps & {
  data?: { route?: 'top' | 'bottom' | 'self' }
}>()

interface XY { x: number; y: number }

/**
 * Build a custom SVG path for loop-back edges.
 * - top route: small arc above the source→target span
 * - bottom route: large arc below, sweeping under intermediate nodes
 * - self route: from the node's right handle, looping up-and-around back to its top handle
 */
function buildLoopPath(
  srcPos: XY, srcSide: Position,
  tgtPos: XY, tgtSide: Position,
  route: 'top' | 'bottom' | 'self',
): string {
  const srcX = srcPos.x
  const srcY = srcPos.y
  const tgtX = tgtPos.x
  const tgtY = tgtPos.y
  const r = 8 // border radius for corners

  if (route === 'self') {
    // 自环：以节点右上角为圆心，半径 20px，顺时针 270°（3/4 圆）
    // 圆心 = 右上角 (srcX - 3, tgtY + 3)
    // 从圆心正左方出发，顺时针经过上方→右方→下方，到圆心正下方
    const radius = 15
    const handleOffset = 3
    const cx = srcX - handleOffset
    const cy = tgtY + handleOffset
    const path = [
      `M ${cx - radius},${cy}`,
      `A ${radius},${radius} 0 0 1 ${cx},${cy - radius}`,
      `A ${radius},${radius} 0 0 1 ${cx + radius},${cy}`,
      `A ${radius},${radius} 0 0 1 ${cx},${cy + radius}`,
    ].join(' ')
    return path
  }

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
  if (route === 'self') {
    // 标签放在节点中心的上边（节点顶部上方 40px）
    // targetX 是节点顶中 handle 的 x，即节点水平中心
    return {
      x: props.targetX,
      y: props.targetY - 40,
    }
  }
  const midX = (props.sourceX + props.targetX) / 2
  const midY = route === 'top'
      ? Math.min(props.sourceY, props.targetY) - 60
      : Math.max(props.sourceY, props.targetY) + 65
  return { x: midX, y: midY }
})

// Render label as a single line. The round info (R2/3) is shown only on
// the node's top-right badge, so the loop edge label only renders the
// main text. Width auto-adapts to content.
const labelMain = computed(() => (props.label ?? '').toString().trim())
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
  <foreignObject
    v-if="props.label"
    :x="labelPos.x - 200"
    :y="labelPos.y - 12"
    width="400"
    height="24"
    :style="{ overflow: 'visible' }"
  >
    <div class="loop-label-wrap">
      <div class="loop-label">
        <span class="loop-label-main">{{ labelMain }}</span>
      </div>
    </div>
  </foreignObject>
</template>

<style scoped>
.loop-edge-path {
  z-index: 10;
}

/* The foreignObject body is a 400px-wide flex container centered on
   labelPos.x. The pill inside is shrink-to-fit (inline-flex +
   white-space: nowrap) so its width matches the text content. */
.loop-label-wrap {
  display: flex;
  justify-content: center;
  width: 400px;
}

.loop-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  box-sizing: border-box;
  padding: 2px 7px;
  border-radius: 6px;
  background: #fffbeb;
  border: 1px solid rgba(245, 158, 11, 0.4);
  color: #d97706;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC',
    'Microsoft YaHei', sans-serif;
  font-size: 11px;
  font-weight: 700;
  line-height: 1.2;
  white-space: nowrap;
  pointer-events: none;
  box-shadow: 0 2px 6px rgba(245, 158, 11, 0.12);
}
</style>
