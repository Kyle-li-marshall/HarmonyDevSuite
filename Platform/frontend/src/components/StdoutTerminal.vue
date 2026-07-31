<script setup lang="ts">
import { ref, nextTick, watch, computed, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { getStdoutPaged } from '../api'
import { presentAgentLogLine } from '../features/tasks/agentLogPresentation'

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
const userNavigated = ref(false) // Track if user manually changed page
let liveRefreshTimer: ReturnType<typeof setInterval> | null = null

const pageSizeOptions = [100, 200, 500, 1000]

// Use pagination when we have a taskId (both live and completed)
const usePagination = computed(() => !!props.taskId)

const displayLines = computed(() => (
  usePagination.value ? pagedLines.value : props.lines
)
  .map(presentAgentLogLine)
  .filter((line): line is string => line !== null && line !== ''))

const displayTotal = computed(() => {
  if (usePagination.value) return totalLines.value
  return props.lines.length
})

async function fetchPage() {
  if (!props.taskId || !props.nodeId || !usePagination.value) return
  const requestedTaskId = props.taskId
  const requestedNodeId = props.nodeId
  const requestedPage = currentPage.value
  const requestedPageSize = pageSize.value
  loadingPage.value = true
  try {
    const res = await getStdoutPaged(
      requestedTaskId,
      requestedNodeId,
      requestedPage,
      requestedPageSize,
    )
    if (
      props.taskId !== requestedTaskId
      || props.nodeId !== requestedNodeId
      || currentPage.value !== requestedPage
      || pageSize.value !== requestedPageSize
    ) return
    pagedLines.value = res.data.lines || []
    totalLines.value = res.data.total || 0
    totalPages.value = res.data.total_pages || 1
  } catch (e) {
    if (
      props.taskId !== requestedTaskId
      || props.nodeId !== requestedNodeId
      || currentPage.value !== requestedPage
      || pageSize.value !== requestedPageSize
    ) return
    console.error('Failed to fetch page:', e)
    pagedLines.value = []
  } finally {
    if (
      props.taskId === requestedTaskId
      && props.nodeId === requestedNodeId
      && currentPage.value === requestedPage
      && pageSize.value === requestedPageSize
    ) loadingPage.value = false
    nextTick(() => {
      if (!container.value) return
      // In pagination mode: scroll to bottom if autoScroll is on AND we're on the last page (live tail)
      // Otherwise scroll to top (user is browsing history)
      if (usePagination.value) {
        if (props.autoScroll && (props.isLive && currentPage.value >= totalPages.value)) {
          container.value.scrollTop = container.value.scrollHeight
        } else {
          container.value.scrollTop = 0
        }
      } else if (props.autoScroll) {
        container.value.scrollTop = container.value.scrollHeight
      }
    })
  }
}

async function refreshCurrentPage() {
  // Silent refresh: don't show loading spinner, just update data
  if (!props.taskId || !props.nodeId || !usePagination.value) return
  const requestedTaskId = props.taskId
  const requestedNodeId = props.nodeId
  const requestedPage = currentPage.value
  const requestedPageSize = pageSize.value
  try {
    const res = await getStdoutPaged(
      requestedTaskId,
      requestedNodeId,
      requestedPage,
      requestedPageSize,
    )
    if (
      props.taskId !== requestedTaskId
      || props.nodeId !== requestedNodeId
      || currentPage.value !== requestedPage
      || pageSize.value !== requestedPageSize
    ) return
    pagedLines.value = res.data.lines || []
    totalLines.value = res.data.total || 0
    const newTotalPages = res.data.total_pages || 1
    // If total pages increased and we're on last page, stay on last page
    if (props.isLive && props.autoScroll && !userNavigated.value && newTotalPages > totalPages.value) {
      totalPages.value = newTotalPages
      currentPage.value = newTotalPages
      await fetchPage()
    } else {
      totalPages.value = newTotalPages
      // Auto-scroll to bottom if autoScroll is on and we're on the last page
      if (props.autoScroll && currentPage.value >= totalPages.value) {
        nextTick(() => {
          if (container.value) container.value.scrollTop = container.value.scrollHeight
        })
      }
    }
  } catch (e) {
    // Silent fail on refresh
  }
}

function startLiveRefresh() {
  stopLiveRefresh()
  if (props.isLive) {
    liveRefreshTimer = setInterval(refreshCurrentPage, 3000)
  }
}

function stopLiveRefresh() {
  if (liveRefreshTimer) {
    clearInterval(liveRefreshTimer)
    liveRefreshTimer = null
  }
}

function scrollToBottom() {
  nextTick(() => {
    if (!container.value || !props.autoScroll) return
    // Works for both pagination and non-pagination mode
    if (usePagination.value) {
      // Only scroll if we're on the last page (live tail)
      if (currentPage.value >= totalPages.value) {
        container.value.scrollTop = container.value.scrollHeight
      }
    } else {
      container.value.scrollTop = container.value.scrollHeight
    }
  })
}

watch(() => props.lines.length, () => {
  if (usePagination.value && props.isLive) {
    refreshCurrentPage()
  } else {
    scrollToBottom()
  }
})
watch(() => pagedLines.value.length, scrollToBottom)

// Re-fetch when node changes or page size changes
watch(() => props.nodeId, () => {
  currentPage.value = 1
  userNavigated.value = false
  if (usePagination.value) {
    fetchPage().then(() => {
      if (props.isLive && props.autoScroll && totalPages.value > 1) {
        currentPage.value = totalPages.value
      }
    })
  }
})

// Re-fetch when pagination mode toggles (e.g., task completes while viewing)
watch(usePagination, (newVal) => {
  if (newVal) {
    currentPage.value = 1
    userNavigated.value = false
    fetchPage()
  }
})

watch(pageSize, () => {
  currentPage.value = 1
  userNavigated.value = false
  if (usePagination.value) fetchPage()
})

watch(currentPage, () => {
  if (usePagination.value) fetchPage()
})

watch(() => props.taskId, () => {
  currentPage.value = 1
  userNavigated.value = false
  if (usePagination.value) fetchPage()
})

// Start/stop live refresh when isLive changes
watch(() => props.isLive, (live) => {
  if (live) {
    startLiveRefresh()
  } else {
    stopLiveRefresh()
    // Final refresh when task stops
    fetchPage()
  }
})

watch(() => props.autoScroll, (enabled) => {
  if (!enabled) return
  userNavigated.value = false
  if (usePagination.value && props.isLive) {
    if (currentPage.value !== totalPages.value) {
      currentPage.value = totalPages.value
    } else {
      refreshCurrentPage()
      scrollToBottom()
    }
  } else {
    scrollToBottom()
  }
})

onMounted(() => {
  if (usePagination.value) {
    // For live tasks, start on last page
    if (props.isLive) {
      // First fetch to get total pages, then jump to last
      fetchPage().then(() => {
        if (totalPages.value > 1) {
          currentPage.value = totalPages.value
        }
      })
    } else {
      fetchPage()
    }
    startLiveRefresh()
  }
})

onUnmounted(() => {
  stopLiveRefresh()
})

function getLineColor(line: string): string {
  if (line.includes('[ERROR]')) return 'text-[var(--accent-red)]'
  if (line.includes('[WARN]')) return 'text-yellow-400'
  if (line.startsWith('✓ ') || line.includes('completed') || line.includes('success')) return 'text-[var(--accent-green)]'
  if (line.startsWith('→ ')) return 'text-[#55c2ff]'
  if (line.startsWith('[')) return 'text-white/85'
  return 'text-white/60'
}

function getLinePrefix(line: string): string {
  if (line.startsWith('✓ ')) return '✓'
  if (line.startsWith('→ ')) return '→'
  if (line.startsWith('✗ ')) return '✗'
  if (line.includes('[ERROR]')) return '✗'
  if (line.includes('[WARN]')) return '⚠'
  if (line.includes('completed') || line.includes('success')) return '✓'
  if (line.includes('===')) return '◆'
  return '·'
}

function getLineText(line: string): string {
  return /^[✓→✗] /.test(line) ? line.slice(2) : line
}

function goFirstPage() { if (currentPage.value > 1) { userNavigated.value = true; currentPage.value = 1 } }
function goPrevPage() { if (currentPage.value > 1) { userNavigated.value = true; currentPage.value-- } }
function goNextPage() {
  if (currentPage.value >= totalPages.value) return
  const nextPage = currentPage.value + 1
  userNavigated.value = nextPage < totalPages.value
  currentPage.value = nextPage
}
function goLastPage() {
  userNavigated.value = false
  if (currentPage.value < totalPages.value) {
    currentPage.value = totalPages.value
  } else {
    refreshCurrentPage()
    scrollToBottom()
  }
}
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
        <span v-if="isLive" class="text-green-400 text-[10px]">● LIVE</span>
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
          <span class="flex-1">{{ getLineText(line) }}</span>
        </div>
      </div>
    </div>
  </div>
</template>
