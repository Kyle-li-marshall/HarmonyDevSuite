<script setup lang="ts">
import { ref, nextTick, watch, computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { getStdoutPaged } from '../api'

const { t } = useI18n()

const props = defineProps<{
  lines: string[]
  autoScroll: boolean
  nodeId: string
  taskId?: string
  isLive?: boolean
}>()

const container = ref<HTMLDivElement | null>(null)

// Pagination state
const pageSize = ref(200)
const currentPage = ref(1)
const totalLines = ref(0)
const totalPages = ref(1)
const pagedLines = ref<string[]>([])
const loadingPage = ref(false)

const pageSizeOptions = [100, 200, 500, 1000]

// Use pagination for completed tasks, direct lines for live tasks
const usePagination = computed(() => props.taskId && !props.isLive)

const displayLines = computed(() => {
  if (usePagination.value) return pagedLines.value
  return props.lines
})

const displayTotal = computed(() => {
  if (usePagination.value) return totalLines.value
  return props.lines.length
})

async function fetchPage() {
  if (!props.taskId || !usePagination.value) return
  loadingPage.value = true
  try {
    const res = await getStdoutPaged(props.taskId, props.nodeId, currentPage.value, pageSize.value)
    pagedLines.value = res.data.lines || []
    totalLines.value = res.data.total || 0
    totalPages.value = res.data.total_pages || 1
  } catch (e) {
    console.error('Failed to fetch page:', e)
    pagedLines.value = []
  } finally {
    loadingPage.value = false
    nextTick(() => {
      if (container.value) container.value.scrollTop = 0
    })
  }
}

function scrollToBottom() {
  nextTick(() => {
    if (container.value && props.autoScroll && !usePagination.value) {
      container.value.scrollTop = container.value.scrollHeight
    }
  })
}

watch(() => props.lines.length, scrollToBottom)

// Re-fetch when node changes or page size changes
watch(() => props.nodeId, () => {
  currentPage.value = 1
  if (usePagination.value) fetchPage()
})

// Re-fetch when pagination mode toggles (e.g., task completes while viewing)
watch(usePagination, (newVal) => {
  if (newVal) {
    currentPage.value = 1
    fetchPage()
  }
})

watch(pageSize, () => {
  currentPage.value = 1
  if (usePagination.value) fetchPage()
})

watch(currentPage, () => {
  if (usePagination.value) fetchPage()
})

watch(() => props.taskId, () => {
  currentPage.value = 1
  if (usePagination.value) fetchPage()
})

onMounted(() => {
  if (usePagination.value) fetchPage()
})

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

function goFirstPage() { if (currentPage.value > 1) currentPage.value = 1 }
function goPrevPage() { if (currentPage.value > 1) currentPage.value-- }
function goNextPage() { if (currentPage.value < totalPages.value) currentPage.value++ }
function goLastPage() { if (currentPage.value < totalPages.value) currentPage.value = totalPages.value }
</script>

<template>
  <div class="h-full flex flex-col bg-[#1e1e2e]">
    <!-- Pagination toolbar -->
    <div v-if="usePagination && displayTotal > 0" class="flex items-center justify-between px-4 py-1.5 border-b border-white/5 text-[12px] text-white/60">
      <div class="flex items-center gap-3">
        <span class="text-white/40">{{ displayTotal }} lines</span>
        <div class="flex items-center gap-1">
          <span class="text-white/40">per page:</span>
          <select v-model="pageSize" class="bg-white/5 text-white/80 border border-white/10 rounded px-1 py-0.5 text-[11px] outline-none cursor-pointer">
            <option v-for="s in pageSizeOptions" :key="s" :value="s" class="bg-[#1e1e2e]">{{ s }}</option>
          </select>
        </div>
      </div>
      <div class="flex items-center gap-2">
        <button @click="goFirstPage" :disabled="currentPage <= 1" class="px-1.5 py-0.5 rounded hover:bg-white/10 disabled:opacity-30 disabled:cursor-not-allowed">⟨⟨</button>
        <button @click="goPrevPage" :disabled="currentPage <= 1" class="px-1.5 py-0.5 rounded hover:bg-white/10 disabled:opacity-30 disabled:cursor-not-allowed">⟨</button>
        <span class="text-white/70 font-mono">{{ currentPage }} / {{ totalPages }}</span>
        <button @click="goNextPage" :disabled="currentPage >= totalPages" class="px-1.5 py-0.5 rounded hover:bg-white/10 disabled:opacity-30 disabled:cursor-not-allowed">⟩</button>
        <button @click="goLastPage" :disabled="currentPage >= totalPages" class="px-1.5 py-0.5 rounded hover:bg-white/10 disabled:opacity-30 disabled:cursor-not-allowed">⟩⟩</button>
      </div>
    </div>

    <!-- Terminal output -->
    <div ref="container" class="flex-1 overflow-auto font-mono text-[13px] leading-[1.7]">
      <div v-if="loadingPage" class="flex items-center justify-center h-full text-white/25 text-sm">
        Loading...
      </div>
      <div v-else-if="displayLines.length === 0" class="flex items-center justify-center h-full text-white/25 text-sm">
        <span v-if="nodeId">{{ t('pipeline.waiting', { node: nodeId }) }}</span>
        <span v-else>{{ t('pipeline.selectNode') }}</span>
      </div>
      <div v-else class="px-4 py-3">
        <div v-for="(line, idx) in displayLines" :key="idx" :class="getLineColor(line)" class="whitespace-pre-wrap break-all flex gap-2">
          <span class="text-white/20 w-5 shrink-0 text-right select-none">{{ getLinePrefix(line) }}</span>
          <span class="flex-1">{{ line }}</span>
        </div>
      </div>
    </div>
  </div>
</template>
