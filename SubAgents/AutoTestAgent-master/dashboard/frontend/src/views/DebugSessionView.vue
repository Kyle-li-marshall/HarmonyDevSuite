<template>
  <div class="debug-session-page">
    <div class="debug-session-header">
      <div class="header-left">
        <UiButton @click="goBack" text class="back-btn">
          <IconArrowLeft :size="16" />
        </UiButton>
        <h1 class="page-title">{{ pageTitle }}</h1>
        <span v-if="caseName" class="case-name-badge">{{ caseName }}</span>
      </div>
      <div class="header-right">
        <UiButton v-if="hasSession" size="small" @click="clearSession">
          清空
        </UiButton>
      </div>
    </div>

    <div class="debug-session-body">
      <CaseNavigator
        v-if="batchCases.length > 1"
        :cases="batchCases"
        :current-index="currentExecIndex ?? 0"
        @select-case="handleCaseSelect"
      />

      <div class="viewer-area">
        <SessionViewer
          v-if="hasSession"
          :key="viewerKey"
          :task-id="sessionTaskId"
          :exec-index="sessionExecIndex"
          :db-path="sessionDbPath"
        />

        <div v-else class="drop-zone" @dragover.prevent="onDragOver" @dragleave="onDragLeave" @drop.prevent="onDrop" :class="{ 'drag-over': isDragging }">
          <div class="drop-zone-content">
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none">
              <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M7 10l5 5 5-5M12 15V3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
            <p class="drop-title">拖入 debug_session.db 文件</p>
            <p class="drop-hint">或从任务列表跳转以加载会话</p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { UiButton, IconArrowLeft, Toast } from '@/ui'
import { getTaskCases } from '@/api'
import type { BatchCaseResult } from '@/types'
import SessionViewer from '@/components/SessionViewer.vue'
import CaseNavigator from '@/components/debug/CaseNavigator.vue'

const props = defineProps<{
  taskId?: string
  execIndex?: string | number
}>()

const router = useRouter()
const route = useRoute()
const batchCases = ref<BatchCaseResult[]>([])
const currentExecIndex = ref<number | undefined>(undefined)
const isDragging = ref(false)
const sessionDbPath = ref<string | undefined>(undefined)
const viewerKey = ref(0)

const hasSession = computed(() => {
  return !!sessionDbPath.value || (!!props.taskId && currentExecIndex.value != null)
})

const sessionTaskId = computed(() => sessionDbPath.value ? undefined : props.taskId)
const sessionExecIndex = computed(() => sessionDbPath.value ? undefined : currentExecIndex.value)

const caseName = computed(() => {
  if (currentExecIndex.value == null) return null
  const caseData = batchCases.value.find(c => c.exec_index === currentExecIndex.value)
  return caseData?.case_name || null
})

const pageTitle = computed(() => {
  if (sessionDbPath.value) return '会话查看器'
  if (props.taskId) return '调试会话'
  return '调试会话'
})

const CACHE_KEY = 'debug-session-last'

function saveToCache() {
  if (props.taskId) {
    const data = { taskId: props.taskId, execIndex: currentExecIndex.value }
    localStorage.setItem(CACHE_KEY, JSON.stringify(data))
  }
}

function loadFromCache(): { taskId: string; execIndex?: number } | null {
  try {
    const raw = localStorage.getItem(CACHE_KEY)
    if (!raw) return null
    const data = JSON.parse(raw)
    if (data?.taskId) return data
  } catch {}
  return null
}

function clearSession() {
  sessionDbPath.value = undefined
  currentExecIndex.value = undefined
  batchCases.value = []
  localStorage.removeItem(CACHE_KEY)
  router.replace({ name: 'debug-session' })
}

function onDragOver(e: DragEvent) {
  isDragging.value = true
  if (e.dataTransfer) {
    e.dataTransfer.dropEffect = 'copy'
  }
}

function onDragLeave() {
  isDragging.value = false
}

function onDrop(e: DragEvent) {
  isDragging.value = false
  const files = e.dataTransfer?.files
  if (!files || files.length === 0) return

  const file = files[0]
  if (!file.name.endsWith('.db') && !file.name.includes('debug_session')) {
    Toast.error('请拖入 debug_session.db 文件')
    return
  }

  const filePath = (file as any).path || file.name
  if (!(file as any).path) {
    Toast.error('浏览器不支持获取文件路径，请使用 Electron 或手动输入路径')
    return
  }

  sessionDbPath.value = filePath
  viewerKey.value++
}

function handleCaseSelect(execIndex: number) {
  if (execIndex === currentExecIndex.value) return
  currentExecIndex.value = execIndex
  sessionDbPath.value = undefined
  viewerKey.value++

  router.replace({
    name: 'debug-session',
    params: { taskId: props.taskId, execIndex },
  })
}

async function fetchBatchCases() {
  if (!props.taskId) return
  try {
    const cases = await getTaskCases(props.taskId)
    batchCases.value = Array.isArray(cases) ? cases : []

    if (batchCases.value.length > 0) {
      if (props.execIndex != null) {
        const idx = typeof props.execIndex === 'string' ? parseInt(props.execIndex) : props.execIndex
        const targetCase = batchCases.value.find(c => c.exec_index === idx)
        currentExecIndex.value = targetCase ? idx : batchCases.value[0].exec_index
      } else {
        currentExecIndex.value = batchCases.value[0].exec_index
      }
    }
  } catch (err) {
    console.error('获取用例列表失败:', err)
    batchCases.value = []
  }
}

function goBack() {
  if (props.taskId) {
    router.push({ name: 'task-detail', params: { id: props.taskId } })
  } else if (window.history.length > 1) {
    router.back()
  } else {
    router.push({ name: 'home' })
  }
}

watch(() => props.execIndex, (newVal) => {
  if (newVal != null) {
    const idx = typeof newVal === 'string' ? parseInt(newVal) : newVal
    if (idx !== currentExecIndex.value) {
      currentExecIndex.value = idx
      viewerKey.value++
    }
  }
})

watch([() => props.taskId, currentExecIndex], () => {
  saveToCache()
})

onMounted(async () => {
  if (props.taskId) {
    await fetchBatchCases()
    if (currentExecIndex.value == null) {
      currentExecIndex.value = 1
    }
  } else {
    const cached = loadFromCache()
    if (cached) {
      router.replace({
        name: 'debug-session',
        params: {
          taskId: cached.taskId,
          ...(cached.execIndex != null ? { execIndex: cached.execIndex } : {}),
        },
      })
    }
  }
})
</script>

<style scoped>
.debug-session-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--bg);
}

.debug-session-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 24px;
  background: var(--card-bg);
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.back-btn {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
}

.page-title {
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary);
  margin: 0;
}

.case-name-badge {
  padding: 4px 12px;
  background: var(--accent-soft);
  color: var(--accent);
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  max-width: 300px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.debug-session-body {
  display: flex;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.viewer-area {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.drop-zone {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 2px dashed var(--border-subtle);
  border-radius: 16px;
  margin: 24px;
  transition: all 0.2s;
  cursor: default;
}

.drop-zone.drag-over {
  border-color: var(--accent);
  background: color-mix(in srgb, var(--accent) 5%, transparent);
}

.drop-zone-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: var(--text-muted);
}

.drop-title {
  font-size: 16px;
  font-weight: 500;
  color: var(--text-primary);
  margin: 0;
}

.drop-hint {
  font-size: 13px;
  color: var(--text-muted);
  margin: 0;
}
</style>
