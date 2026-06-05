<template>
  <div class="step-sidebar">
    <div class="sidebar-header">
      <span class="sidebar-title">
        步骤列表
        <span v-if="isRunning" class="running-badge">
          <span class="running-dot-sm"></span>执行中
        </span>
      </span>
      <span v-if="steps.length > 0" class="sidebar-count">{{ steps.length }} 步</span>
    </div>
    
    <template v-if="steps.length > 0">
      <div class="sidebar-item sidebar-item-pinned"
        :class="{ active: activeStep === 'task' }"
        @click="$emit('scrollToTarget', 'task')"
      >
        <span class="sidebar-step-num">
          <IconDocument :size="12" />
        </span>
        <span class="sidebar-step-action">任务输入</span>
      </div>

      <div class="sidebar-divider"></div>

      <div class="sidebar-list">
        <div
          v-for="group in steps"
          :key="group.step"
          :class="['sidebar-item', { active: activeStep === group.step }]"
          @click="$emit('scrollToStep', group.step)"
        >
          <span class="sidebar-step-num">{{ group.step }}</span>
          <span class="sidebar-step-action">{{ getStepAction(group) }}</span>
        </div>
      </div>

      <template v-if="finalResult">
        <div class="sidebar-divider"></div>
        <div :class="['sidebar-item sidebar-item-pinned', 
          { active: activeStep === 'final' },
          resultState === 'pass' ? 'sidebar-final-ok' : resultState === 'unknown' ? 'sidebar-final-unknown' : 'sidebar-final-fail']"
          @click="$emit('scrollToTarget', 'final')"
        >
          <span :class="['sidebar-step-num', resultState === 'pass' ? 'num-ok' : resultState === 'unknown' ? 'num-unknown' : 'num-fail']">
            <IconCheck v-if="resultState === 'pass'" :size="12" />
            <IconWarning v-else-if="resultState === 'unknown'" :size="12" />
            <IconClose v-else :size="12" />
          </span>
          <span class="sidebar-step-action">最终结果</span>
        </div>
      </template>
    </template>
    
    <div v-else class="sidebar-empty">
      <p class="empty-text">暂无步骤</p>
      <p v-if="isRunning" class="empty-hint">执行中...</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { IconCheck, IconClose, IconDocument, IconWarning } from '@/ui'
import type { ReportEvent } from '@/types'

interface StepGroup {
  step: number
  observation?: ReportEvent
  thinking?: ReportEvent
  toolCall?: ReportEvent
  toolStart?: ReportEvent
  toolEnd?: ReportEvent
  beforeScreenshot: string | null
  afterScreenshot: string | null
  observationScreenshot: string | null
}

defineProps<{
  steps: StepGroup[]
  activeStep: number | string
  isRunning: boolean
  resultState: 'pass' | 'fail' | 'unknown'
  finalResult: string | null
}>()

defineEmits<{
  'scrollToStep': [step: number]
  'scrollToTarget': [target: string]
}>()

function toolLabel(ev: ReportEvent): string {
  const name = ev.data?.tool_name || ev.content.replace(/^Called:\s*/, '')
  const actionMap: Record<string, string> = {
    click: '点击', swipe: '滑动', input_text: '输入', start_app: '启动应用',
    go_home: '回主屏', unlock_screen: '解锁', get_current_app: '获取应用',
    double_click: '双击', long_press: '长按', back: '返回', screenshot: '截图'
  }
  const action = ev.data?.action || ev.data?.arguments?.action
  const label = actionMap[action] || action || name
  return label
}

function getStepAction(group: StepGroup): string {
  if (group.toolCall?.data?.arguments?.log) return group.toolCall.data.arguments.log
  if (group.toolCall) return toolLabel(group.toolCall)
  return '观察'
}
</script>

<style scoped>
.step-sidebar {
  width: 280px;
  background: var(--card-bg);
  border-right: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  height: 100%;
}

.sidebar-header {
  display: flex;
  align-items: center;
  padding: 14px 16px;
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
}

.sidebar-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}

.sidebar-count {
  font-size: 11px;
  color: var(--text-muted);
  margin-left: auto;
  background: var(--bg);
  padding: 2px 8px;
  border-radius: 10px;
  font-weight: 500;
}

.running-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-left: 8px;
  font-size: 12px;
  font-weight: 500;
  color: var(--accent);
}

.running-dot-sm {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
  animation: pulse 1.5s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.sidebar-list {
  flex: 1;
  overflow-y: auto;
  padding: 0;
}

.sidebar-item-pinned {
  flex-shrink: 0;
}

.sidebar-divider {
  height: 1px;
  margin: 4px 16px;
  background: var(--border-subtle);
  flex-shrink: 0;
}

.sidebar-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 16px;
  cursor: pointer;
  transition: all 0.15s ease;
  position: relative;
  border-left: 3px solid transparent;
}

.sidebar-item:hover {
  background: var(--hover-bg);
}

.sidebar-item.active {
  background: var(--accent-soft);
  border-left-color: var(--accent);
}

.sidebar-step-num {
  width: 22px;
  height: 22px;
  border-radius: 6px;
  background: var(--bg);
  border: 1px solid var(--border-subtle);
  color: var(--text-muted);
  font-size: 11px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-top: -1px;
  transition: all 0.15s ease;
}

.sidebar-item.active .sidebar-step-num {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
  box-shadow: 0 2px 6px rgba(79, 110, 247, 0.3);
}

.sidebar-step-action {
  font-size: 13px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  line-height: 1.4;
}

.sidebar-item:hover .sidebar-step-action {
  color: var(--text-primary);
}

.sidebar-item.active .sidebar-step-action {
  color: var(--accent);
  font-weight: 500;
}

.sidebar-final-ok .sidebar-step-action {
  color: var(--success);
  font-weight: 600;
}
.sidebar-final-fail .sidebar-step-action {
  color: var(--danger);
  font-weight: 600;
}
.sidebar-final-unknown .sidebar-step-action {
  color: var(--warning);
  font-weight: 600;
}
.num-ok {
  background: var(--success) !important;
  border-color: var(--success) !important;
  color: #fff !important;
  box-shadow: 0 2px 6px rgba(45, 164, 78, 0.3);
}
.num-fail {
  background: var(--danger) !important;
  border-color: var(--danger) !important;
  color: #fff !important;
  box-shadow: 0 2px 6px rgba(207, 34, 46, 0.3);
}
.num-unknown {
  background: var(--warning) !important;
  border-color: var(--warning) !important;
  color: #fff !important;
  box-shadow: 0 2px 6px rgba(212, 167, 44, 0.3);
}

.sidebar-list::-webkit-scrollbar {
  width: 4px;
}

.sidebar-list::-webkit-scrollbar-track {
  background: transparent;
}

.sidebar-list::-webkit-scrollbar-thumb {
  background: var(--border-subtle);
  border-radius: 2px;
}

.sidebar-list::-webkit-scrollbar-thumb:hover {
  background: var(--text-muted);
}

.sidebar-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 32px 16px;
  color: var(--text-muted);
}

.sidebar-empty .empty-text {
  font-size: 13px;
  margin: 0 0 8px;
}

.sidebar-empty .empty-hint {
  font-size: 12px;
  color: var(--accent);
  margin: 0;
}
</style>
