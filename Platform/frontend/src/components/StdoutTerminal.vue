<script setup lang="ts">
import { ref, nextTick, watch } from 'vue'

const props = defineProps<{
  lines: string[]
  autoScroll: boolean
  nodeId: string
}>()

const container = ref<HTMLDivElement | null>(null)

function scrollToBottom() {
  nextTick(() => {
    if (container.value && props.autoScroll) {
      container.value.scrollTop = container.value.scrollHeight
    }
  })
}

watch(() => props.lines.length, scrollToBottom)

function getLineColor(line: string): string {
  if (line.includes('[ERROR]')) return 'text-red-400'
  if (line.includes('[WARN]')) return 'text-yellow-400'
  if (line.includes('completed') || line.includes('success')) return 'text-green-400'
  if (line.startsWith('[')) return 'text-white/90'
  return 'text-white/70'
}
</script>

<template>
  <div ref="container" class="h-full overflow-auto bg-[#1a1a2e] font-mono text-sm leading-relaxed">
    <div v-if="lines.length === 0" class="flex items-center justify-center h-full text-white/30 text-sm">
      <span v-if="nodeId">等待输出 {{ nodeId }}...</span>
      <span v-else>选择一个节点查看输出</span>
    </div>
    <div v-else class="px-4 py-3">
      <div v-for="(line, idx) in lines" :key="idx" :class="getLineColor(line)" class="whitespace-pre-wrap break-all">
        {{ line }}
      </div>
    </div>
  </div>
</template>