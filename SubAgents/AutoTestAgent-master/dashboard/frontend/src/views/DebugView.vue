<template>
  <div class="debug-page">
    <div class="debug-header">
      <div class="header-left">
        <UiButton @click="goBack" text class="back-btn">
          <IconArrowLeft :size="16" />
        </UiButton>
        <h1 class="page-title">调试对话</h1>
      </div>
      <div class="header-right">
        <UiButton v-if="panelRef" type="danger" size="small" @click="handleStop">
          停止调试
        </UiButton>
      </div>
    </div>

    <DebugChatPanel :api="api" ref="panelRef" />
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { IconArrowLeft, UiButton } from '@/ui'
import { checkBatchCaseDebugSession, startBatchCaseDebugSession, getBatchCaseDebugHistory, stopBatchCaseDebugSession, getBatchCaseDebugChatUrl } from '@/api'
import DebugChatPanel from '@/components/DebugChatPanel.vue'

const props = defineProps<{ id: string }>()
const router = useRouter()

const panelRef = ref<InstanceType<typeof DebugChatPanel> | null>(null)

const api = {
  checkSession: () => checkBatchCaseDebugSession(props.id, 1),
  startSession: () => startBatchCaseDebugSession(props.id, 1),
  getHistory: () => getBatchCaseDebugHistory(props.id, 1),
  getChatUrl: () => getBatchCaseDebugChatUrl(props.id, 1),
  stopSession: () => stopBatchCaseDebugSession(props.id, 1),
}

function handleStop() {
  if (panelRef.value) {
    panelRef.value.handleStop()
  }
}

function goBack() {
  router.push({ name: 'task-detail', params: { id: props.id } })
}
</script>

<style scoped>
.debug-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--bg);
}

.debug-header {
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
}

.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
