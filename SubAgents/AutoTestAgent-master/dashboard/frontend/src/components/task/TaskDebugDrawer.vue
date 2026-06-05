<template>
  <Teleport to="body">
    <Transition name="drawer-fade">
      <div v-if="modelValue" class="ui-drawer-mask" @click.self="handleClose">
        <Transition name="drawer-slide">
          <div v-if="modelValue" class="ui-drawer">
            <div class="ui-drawer-header">
              <span class="ui-drawer-title">调试对话</span>
              <button class="ui-drawer-close" @click="handleClose">
                <IconClose :size="16" />
              </button>
            </div>
            <div class="ui-drawer-body">
              <DebugChatPanel v-if="api" :api="api" ref="panelRef" />
            </div>
          </div>
        </Transition>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { IconClose } from '@/ui'
import DebugChatPanel from '@/components/DebugChatPanel.vue'

defineProps<{
  modelValue: boolean
  api: {
    checkSession: () => Promise<{ has_session: boolean; active: boolean }>
    startSession: () => Promise<{ status: string }>
    getHistory: () => Promise<{ history: { role: string; content: string }[] }>
    getChatUrl: () => string
    stopSession: () => Promise<{ status: string }>
  } | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'close': []
}>()

const panelRef = ref<InstanceType<typeof DebugChatPanel> | null>(null)

function handleClose() {
  if (panelRef.value) {
    panelRef.value.handleStop()
  }
  emit('close')
  emit('update:modelValue', false)
}
</script>

<style scoped>
.ui-drawer-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  z-index: 300;
  display: flex;
  justify-content: flex-end;
}
.ui-drawer {
  width: 480px;
  max-width: 90vw;
  height: 100%;
  background: var(--card-bg);
  box-shadow: -4px 0 24px rgba(0, 0, 0, 0.15);
  display: flex;
  flex-direction: column;
}
.ui-drawer-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border-subtle);
}
.ui-drawer-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-primary);
}
.ui-drawer-close {
  width: 32px;
  height: 32px;
  border: none;
  background: transparent;
  border-radius: 6px;
  color: var(--text-muted);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.ui-drawer-close:hover {
  background: var(--hover-bg);
  color: var(--text-primary);
}
.ui-drawer-body {
  flex: 1;
  overflow-y: auto;
  padding: 0;
}
.drawer-fade-enter-active,
.drawer-fade-leave-active {
  transition: opacity 0.2s ease;
}
.drawer-fade-enter-from,
.drawer-fade-leave-to {
  opacity: 0;
}
.drawer-slide-enter-active,
.drawer-slide-leave-active {
  transition: transform 0.25s ease;
}
.drawer-slide-enter-from,
.drawer-slide-leave-to {
  transform: translateX(100%);
}
</style>
