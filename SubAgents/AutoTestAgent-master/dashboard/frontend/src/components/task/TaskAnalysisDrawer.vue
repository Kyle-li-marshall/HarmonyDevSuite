<template>
  <Teleport to="body">
    <Transition name="drawer-fade">
      <div v-if="modelValue" class="ui-drawer-mask" @click.self="handleClose">
        <Transition name="drawer-slide">
          <div v-if="modelValue" class="ui-drawer">
            <div class="ui-drawer-header">
              <span class="ui-drawer-title">{{ title }}</span>
              <button class="ui-drawer-close" @click="handleClose">
                <IconClose :size="16" />
              </button>
            </div>
            <div class="ui-drawer-body analysis-drawer-body">
              <div v-if="isTaskAnalyzing && taskProgress" class="task-analysis-progress">
                <div class="progress-bar">
                  <div class="progress-fill" :style="{ width: taskProgress + '%' }"></div>
                </div>
                <span class="progress-text">{{ taskProgressText }}</span>
              </div>
              <div v-if="isAnalyzing && !content" class="analysis-loading">
                <IconLoading :size="20" class="icon-spin" />
                <span>正在分析执行质量...</span>
              </div>
              <div v-if="content" class="analysis-content" v-html="renderedContent"></div>
            </div>
          </div>
        </Transition>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { IconClose, IconLoading } from '@/ui'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

const props = defineProps<{
  modelValue: boolean
  title: string
  content: string
  isAnalyzing: boolean
  isTaskAnalyzing: boolean
  taskProgress: number
  taskProgressText: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'close': []
}>()

const renderedContent = computed(() => {
  if (!props.content) return ''
  const rawHtml = marked.parse(props.content, { breaks: true, gfm: true }) as string
  return DOMPurify.sanitize(rawHtml)
})

function handleClose() {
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
  padding: 20px;
}
.analysis-drawer-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.task-analysis-progress {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.progress-bar {
  height: 6px;
  background: var(--border-subtle);
  border-radius: 3px;
  overflow: hidden;
}
.progress-fill {
  height: 100%;
  background: var(--accent);
  border-radius: 3px;
  transition: width 0.3s ease;
}
.progress-text {
  font-size: 13px;
  color: var(--text-muted);
}
.analysis-loading {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--text-muted);
  padding: 20px 0;
}
.icon-spin {
  animation: spin 1s linear infinite;
}
@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
.analysis-content {
  font-size: 14px;
  line-height: 1.7;
  color: var(--text-primary);
}
.analysis-content :deep(h1),
.analysis-content :deep(h2),
.analysis-content :deep(h3) {
  margin-top: 1.5em;
  margin-bottom: 0.5em;
  font-weight: 600;
}
.analysis-content :deep(h1) { font-size: 1.4em; }
.analysis-content :deep(h2) { font-size: 1.2em; }
.analysis-content :deep(h3) { font-size: 1.1em; }
.analysis-content :deep(p) {
  margin: 0.8em 0;
}
.analysis-content :deep(ul),
.analysis-content :deep(ol) {
  padding-left: 1.5em;
  margin: 0.8em 0;
}
.analysis-content :deep(li) {
  margin: 0.4em 0;
}
.analysis-content :deep(code) {
  background: var(--hover-bg);
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 0.9em;
  font-family: 'JetBrains Mono', 'Fira Code', monospace;
}
.analysis-content :deep(pre) {
  background: var(--bg);
  padding: 12px 16px;
  border-radius: 8px;
  overflow-x: auto;
  margin: 1em 0;
}
.analysis-content :deep(pre code) {
  background: transparent;
  padding: 0;
}
.analysis-content :deep(blockquote) {
  border-left: 3px solid var(--accent);
  padding-left: 12px;
  margin: 1em 0;
  color: var(--text-secondary);
}
.analysis-content :deep(strong) {
  font-weight: 600;
  color: var(--text-primary);
}
.analysis-content :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 1em 0;
}
.analysis-content :deep(th),
.analysis-content :deep(td) {
  border: 1px solid var(--border-subtle);
  padding: 8px 12px;
  text-align: left;
}
.analysis-content :deep(th) {
  background: var(--bg);
  font-weight: 600;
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
