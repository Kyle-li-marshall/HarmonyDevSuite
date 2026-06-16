<script setup lang="ts">
import { ref, nextTick, watch } from 'vue'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()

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
  if (line.includes('[ERROR]')) return 'text-[var(--accent-red)]'
  if (line.includes('[WARN]')) return 'text-yellow-400'
  if (line.includes('completed') || line.includes('success')) return 'text-[var(--accent-green)]'
  if (line.startsWith('[')) return 'text-white/85'
  return 'text-white/60'
}

function getLinePrefix(line: string): string {
  if (line.includes('[ERROR]')) return '✗'
  if (line.includes('[WARN]')) return '⚠'
  if (line.includes('completed') || line.includes('success')) return '✓'
  if (line.includes('===')) return '◆'
  return '·'
}
</script>

<template>
  <div ref="container" class="h-full overflow-auto bg-[#1e1e2e] font-mono text-[13px] leading-[1.7]">
    <div v-if="lines.length === 0" class="flex items-center justify-center h-full text-white/25 text-sm">
      <span v-if="nodeId">{{ t('pipeline.waiting', { node: nodeId }) }}</span>
      <span v-else>{{ t('pipeline.selectNode') }}</span>
    </div>
    <div v-else class="px-4 py-3">
      <div v-for="(line, idx) in lines" :key="idx" :class="getLineColor(line)" class="whitespace-pre-wrap break-all flex gap-2">
        <span class="text-white/20 w-5 shrink-0 text-right select-none">{{ getLinePrefix(line) }}</span>
        <span class="flex-1">{{ line }}</span>
      </div>
    </div>
  </div>
</template>