<template>
  <div class="execution-body">
    <CaseStepSidebar
      :steps="steps"
      :active-step="activeStep"
      :is-running="isRunning"
      :result-state="resultState"
      :final-result="finalResult"
      @scroll-to-step="scrollToStep"
      @scroll-to-target="scrollToTarget"
    />

    <div class="right-panel">
      <div class="case-header">
        <div class="case-header-left" :class="{ 'is-clickable': hasBatchCases }" @click="toggleCaseDropdown">
          <svg v-if="hasBatchCases" :class="['switch-arrow', { 'is-open': caseDropdownOpen }]" width="14" height="14" viewBox="0 0 14 14" fill="none">
            <path d="M5.25 3.5L8.75 7L5.25 10.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
          <span class="case-label">用例</span>
          <span class="case-num font-mono">#{{ caseIndex }}</span>
          <span v-if="caseDesc" class="case-desc">{{ caseDesc }}</span>
        </div>
        <div class="case-header-right">
          <slot name="topbar-right"></slot>
        </div>

        <Transition name="dropdown">
          <div v-if="hasBatchCases && caseDropdownOpen" class="case-dropdown" @click.stop>
            <div class="dropdown-search-row">
              <UiInput
                v-model="caseSearch"
                placeholder="搜索用例..."
                clearable
                size="small"
                class="dropdown-search"
              />
            </div>
            <div v-if="filteredBatchCases.length > 0" class="case-list">
              <div
                v-for="c in filteredBatchCases"
                :key="c.exec_index"
                :class="['case-row', { 'is-active': caseIndex === c.exec_index }]"
                @click="onSelectCase(c.exec_index)"
              >
                <span :class="['case-dot', `dot-${c.status.toLowerCase()}`]"></span>
                <span class="case-idx font-mono">#{{ c.exec_index }}</span>
                <span class="case-name">{{ c.test_steps || c.case_name }}</span>
                <span v-if="c.duration_seconds" class="case-dur font-mono">{{ c.duration_seconds }}s</span>
                <span v-if="c.annotation" :class="['case-ann-dot', c.annotation.human_result === 'PASS' ? 'ann-pass' : 'ann-fail']" :title="`人工: ${c.annotation.human_result}`"></span>
                <UiTag :type="caseStatusType(c.status)" size="small" class="case-tag">{{ c.status }}</UiTag>
              </div>
            </div>
            <div v-else class="batch-empty">
              <p>暂无匹配用例</p>
            </div>
          </div>
        </Transition>
      </div>
      
      <div class="main-content" ref="mainContentRef">
        <div v-if="isRunning && steps.length === 0" class="running-state">
          <div class="running-visual">
            <IconLoading :size="28" class="icon-spin" />
          </div>
          <p class="running-text">任务执行中，等待报告数据...</p>
          <p class="running-hint">点击「日志」按钮查看实时日志</p>
        </div>

        <CaseTimeline
          v-if="steps.length > 0"
          :steps="steps"
          :is-running="isRunning"
          :result-state="resultState"
          :final-result="finalResult"
          :last-observation="lastObservation"
          :case-desc="caseDesc"
          :screenshot-height="screenshotHeight"
          :is-image-failed="isImageFailed"
          :step-tokens="props.reportData?.step_tokens || []"
          @preview-image="previewImage"
          @handle-img-error="handleImgError"
          @view-api-record="(step) => emit('viewApiRecord', step)"
        />
      </div>

      <Transition name="fade">
        <button v-if="showFollowButton" class="follow-latest-btn" @click="toggleAutoFollow" title="开启自动跟随">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <path d="M8 3v10M4 9l4 4 4-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
          <span>跟随最新</span>
        </button>
      </Transition>
      <Transition name="fade">
        <div v-if="autoFollow && isRunning" class="auto-follow-indicator">
          <span class="follow-dot"></span>
          <span>自动跟随中</span>
        </div>
      </Transition>
    </div>

    <Teleport to="body">
      <div v-if="previewVisible" class="preview-overlay" @click="previewVisible = false">
        <button class="preview-close" @click="previewVisible = false">
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none"><path d="M4 4l12 12M16 4L4 16" stroke="white" stroke-width="2" stroke-linecap="round"/></svg>
        </button>
        <div class="preview-img-container" @click.stop>
          <img :src="previewUrl" class="preview-img" />
          <template v-if="previewMarkers">
            <div v-if="previewMarkers.clickPoint" class="preview-marker preview-marker-click"
              :style="{ left: (previewMarkers.clickPoint[0] * 100) + '%', top: (previewMarkers.clickPoint[1] * 100) + '%' }">
              <span class="preview-marker-ring"></span>
              <span class="preview-marker-dot"></span>
            </div>
            <template v-if="previewMarkers.swipeStart && previewMarkers.swipeEnd">
              <div class="preview-marker preview-marker-swipe-start"
                :style="{ left: (previewMarkers.swipeStart[0] * 100) + '%', top: (previewMarkers.swipeStart[1] * 100) + '%' }">
                <span class="preview-swipe-label preview-swipe-label-start">起</span>
              </div>
              <div class="preview-marker preview-marker-swipe-end"
                :style="{ left: (previewMarkers.swipeEnd[0] * 100) + '%', top: (previewMarkers.swipeEnd[1] * 100) + '%' }">
                <span class="preview-swipe-label preview-swipe-label-end">终</span>
              </div>
              <svg class="preview-swipe-line" viewBox="0 0 100 100" preserveAspectRatio="none">
                <defs>
                  <marker id="preview-arrow" markerWidth="4" markerHeight="4" refX="3" refY="2" orient="auto">
                    <path d="M0,0 L4,2 L0,4 Z" fill="#10b981" />
                  </marker>
                </defs>
                <line :x1="previewMarkers.swipeStart[0] * 100" :y1="previewMarkers.swipeStart[1] * 100"
                      :x2="previewMarkers.swipeEnd[0] * 100" :y2="previewMarkers.swipeEnd[1] * 100"
                      stroke="#10b981" stroke-width="0.6" marker-end="url(#preview-arrow)" />
              </svg>
            </template>
          </template>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { IconLoading, UiInput, UiTag } from '@/ui'
import { debugLog } from '@/api'
import type { ReportData, ReportEvent, BatchCaseResult } from '@/types'
import CaseStepSidebar from '@/components/case/CaseStepSidebar.vue'
import CaseTimeline from '@/components/case/CaseTimeline.vue'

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
  actionType: string | null
  clickPoint: [number, number] | null
  swipeStart: [number, number] | null
  swipeEnd: [number, number] | null
}

const props = defineProps<{
  reportData: ReportData | null
  status: string
  result?: string
  caseIndex?: number
  caseDesc?: string
  batchCases?: BatchCaseResult[]
}>()

const emit = defineEmits<{
  (e: 'selectCase', index: number): void
  (e: 'viewApiRecord', stepNumber: number): void
}>()

const hasBatchCases = computed(() => props.batchCases && props.batchCases.length > 0)
const caseDropdownOpen = ref(false)
const caseSearch = ref('')

const filteredBatchCases = computed(() => {
  if (!props.batchCases) return []
  if (!caseSearch.value) return props.batchCases
  const q = caseSearch.value.toLowerCase()
  return props.batchCases.filter(c =>
    c.test_steps.toLowerCase().includes(q) ||
    c.case_name.toLowerCase().includes(q) ||
    String(c.exec_index).includes(q)
  )
})

function toggleCaseDropdown() {
  if (!hasBatchCases.value) return
  caseDropdownOpen.value = !caseDropdownOpen.value
}

function onSelectCase(index: number) {
  emit('selectCase', index)
  caseDropdownOpen.value = false
}

function caseStatusType(status: string): 'success' | 'danger' | 'warning' | 'info' {
  switch (status) {
    case 'PASS': return 'success'
    case 'FAIL': return 'danger'
    case 'UNKNOWN': return 'warning'
    case 'running': return 'info'
    default: return 'warning'
  }
}

const previewVisible = ref(false)
const previewUrl = ref('')
const screenshotHeight = ref(parseInt(localStorage.getItem('screenshotHeight') || '280'))
const activeStep = ref<number | string>(0)
const mainContentRef = ref<HTMLElement | null>(null)
const userAtBottom = ref(true)

function onStorageChange(e: StorageEvent) {
  if (e.key === 'screenshotHeight' && e.newValue) {
    screenshotHeight.value = parseInt(e.newValue)
  }
}

let disposed = false
let skipNextScroll = false

debugLog('[AutoFollow] component setup, initial state', { status: props.status })

function onScroll() {
  if (disposed) return
  if (skipNextScroll) {
    skipNextScroll = false
    return
  }
  const el = mainContentRef.value
  if (!el) return
  const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 80
  const wasAtBottom = userAtBottom.value
  userAtBottom.value = atBottom
  
  if (atBottom && isRunning.value && !autoFollow.value) {
    autoFollow.value = true
  } else if (!atBottom && wasAtBottom && autoFollow.value) {
    autoFollow.value = false
  }
  
  syncActiveStep(el)
}

let scrollSyncSkip = false

function syncActiveStep(el: HTMLElement) {
  if (scrollSyncSkip) {
    scrollSyncSkip = false
    return
  }
  const items = el.querySelectorAll('.tl-item')
  if (!items.length) return
  
  const containerTop = el.getBoundingClientRect().top
  let currentStep: number | string = 'task'
  
  for (const item of items) {
    const rect = item.getBoundingClientRect()
    if (rect.top - containerTop <= 100) {
      const stepAttr = item.getAttribute('data-step')
      if (stepAttr) {
        const num = Number(stepAttr)
        currentStep = isNaN(num) ? stepAttr : num
      }
    }
  }
  
  if (activeStep.value !== currentStep) {
    activeStep.value = currentStep
  }
}

const isRunning = computed(() => props.status === 'running' || props.status === 'pending')
const resultState = computed<'pass' | 'fail' | 'unknown'>(() => {
  if (props.status === 'PASS') return 'pass'
  if (props.status === 'UNKNOWN' || props.status === 'completed') return 'unknown'
  return 'fail'
})
const autoFollow = ref(isRunning.value)

watch(isRunning, (newVal) => {
  if (!newVal) {
    autoFollow.value = false
  }
})

function toggleAutoFollow() {
  if (disposed) return
  autoFollow.value = true
  skipNextScroll = true
  const el = mainContentRef.value
  if (el) {
    el.scrollTop = el.scrollHeight
  }
}

const steps = computed<StepGroup[]>(() => {
  if (!props.reportData?.events) return []
  const groups: Map<number, StepGroup> = new Map()

  for (const ev of props.reportData.events) {
    const s = ev.step_number
    if (s == null || s <= 0) continue

    if (!groups.has(s)) groups.set(s, { step: s, beforeScreenshot: null, afterScreenshot: null, observationScreenshot: null, actionType: null, clickPoint: null, swipeStart: null, swipeEnd: null })
    const g = groups.get(s)!
    if (ev.event_type === 'planner_observation') {
      if (!g.observationScreenshot && ev.screenshot_url) {
        g.observation = ev
        g.observationScreenshot = ev.screenshot_url
      }
    }
    else if (ev.event_type === 'planner_thinking') g.thinking = ev
    else if (ev.event_type === 'planner_tool_call') g.toolCall = ev
    else if (ev.event_type === 'mcp_tool_start') {
      g.toolStart = ev
      if (ev.screenshot_url) g.beforeScreenshot = ev.screenshot_url
      const d = ev.data
      if (d) {
        g.actionType = d.action || d.tool_name || null
        if (d.point && Array.isArray(d.point) && d.point.length === 2) {
          g.clickPoint = [d.point[0], d.point[1]]
        }
        if (d.start && Array.isArray(d.start) && d.start.length === 2) {
          g.swipeStart = [d.start[0], d.start[1]]
        }
        if (d.end && Array.isArray(d.end) && d.end.length === 2) {
          g.swipeEnd = [d.end[0], d.end[1]]
        }
      }
    }
    else if (ev.event_type === 'mcp_tool_end') {
      g.toolEnd = ev
      if (ev.screenshot_url) g.afterScreenshot = ev.screenshot_url
    }
  }

  const all = Array.from(groups.values()).sort((a, b) => a.step - b.step)
  if (all.length === 0) return all
  
  if (isRunning.value) {
    const complete = all.filter(g => g.toolEnd)
    if (complete.length > 0) {
      const lastComplete = complete[complete.length - 1]
      const nextStep = all.find(g => g.step === lastComplete.step + 1)
      lastObservation.value = nextStep?.observationScreenshot || null
    } else {
      lastObservation.value = all[0]?.observationScreenshot || null
    }
    return complete
  }
  
  const last = all[all.length - 1]
  if (!last.toolCall && !last.beforeScreenshot && !last.afterScreenshot && !last.thinking) {
    lastObservation.value = last.observationScreenshot
    return all.slice(0, -1)
  }
  lastObservation.value = null
  return all
})

const showFollowButton = computed(() => isRunning.value && !autoFollow.value && steps.value.length > 0)

watch(() => steps.value.length, (_newLen, _oldLen) => {
  if (disposed) return
  if (!isRunning.value) return
  if (!autoFollow.value) return
  nextTick(() => {
    if (disposed) return
    const el = mainContentRef.value
    if (el) {
      el.scrollTop = el.scrollHeight
    }
  })
})

const lastObservation = ref<string | null>(null)

const finalResult = computed(() => {
  if (!props.reportData?.events) return props.result || null
  const endEvent = props.reportData.events.find(e => e.event_type === 'task_end')
  if (endEvent) return endEvent.content
  return props.result || null
})

const previewMarkers = ref<{ clickPoint: [number, number] | null; swipeStart: [number, number] | null; swipeEnd: [number, number] | null } | null>(null)

function previewImage(url: string, group?: StepGroup) {
  previewUrl.value = url
  if (group && (group.clickPoint || group.swipeStart)) {
    previewMarkers.value = { clickPoint: group.clickPoint, swipeStart: group.swipeStart, swipeEnd: group.swipeEnd }
  } else {
    previewMarkers.value = null
  }
  previewVisible.value = true
}

const failedImages = ref<Set<string>>(new Set())

function handleImgError(url: string) {
  failedImages.value.add(url)
}

function isImageFailed(url: string): boolean {
  return failedImages.value.has(url)
}

function smoothScrollTo(container: HTMLElement, targetTop: number, duration = 150) {
  const startTop = container.scrollTop
  const distance = targetTop - startTop
  const startTime = performance.now()

  function step(currentTime: number) {
    const elapsed = currentTime - startTime
    const progress = Math.min(elapsed / duration, 1)
    const easeOut = 1 - Math.pow(1 - progress, 3)
    container.scrollTop = startTop + distance * easeOut
    if (progress < 1) {
      requestAnimationFrame(step)
    }
  }
  requestAnimationFrame(step)
}

function scrollToStep(step: number) {
  activeStep.value = step
  scrollSyncSkip = true
  const el = mainContentRef.value?.querySelector(`[data-step="${step}"]`)
  if (el && mainContentRef.value) {
    const container = mainContentRef.value
    const elHTMLElement = el as HTMLElement
    const elRect = elHTMLElement.getBoundingClientRect()
    const containerRect = container.getBoundingClientRect()
    const elTop = elRect.top - containerRect.top + container.scrollTop - 20
    smoothScrollTo(container, elTop)
  }
}

function scrollToTarget(target: string) {
  activeStep.value = target
  scrollSyncSkip = true
  const el = mainContentRef.value?.querySelector(`[data-step="${target}"]`)
  if (el && mainContentRef.value) {
    const container = mainContentRef.value
    const elHTMLElement = el as HTMLElement
    const elRect = elHTMLElement.getBoundingClientRect()
    const containerRect = container.getBoundingClientRect()
    const elTop = elRect.top - containerRect.top + container.scrollTop - 20
    smoothScrollTo(container, elTop)
  }
}

onMounted(() => {
  window.addEventListener('storage', onStorageChange)
  mainContentRef.value?.addEventListener('scroll', onScroll)
})

onUnmounted(() => {
  disposed = true
  window.removeEventListener('storage', onStorageChange)
  mainContentRef.value?.removeEventListener('scroll', onScroll)
})
</script>

<style scoped>
.execution-body {
  display: flex;
  flex: 1;
  min-height: 0;
  position: relative;
}

.right-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  height: 100%;
  overflow: hidden;
  position: relative;
}

.case-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: linear-gradient(to bottom, var(--card-bg), color-mix(in srgb, var(--bg) 40%, var(--card-bg)));
  flex-shrink: 0;
  position: relative;
  gap: 16px;
}

.case-header-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1;
  cursor: default;
  border-radius: 8px;
  transition: background 0.15s ease;
  padding: 8px 12px;
}

.case-header-left.is-clickable {
  cursor: pointer;
}

.case-header-left.is-clickable:hover {
  background: var(--hover-bg);
}

.case-header-right {
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex-shrink: 0;
  padding-left: 16px;
  border-left: 1px solid var(--border-subtle);
}

.switch-arrow {
  color: var(--accent);
  transition: transform 0.2s ease;
  flex-shrink: 0;
}
.switch-arrow.is-open {
  transform: rotate(90deg);
}

.case-dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  right: 0;
  margin-top: 4px;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  box-shadow: 0 12px 48px rgba(0, 0, 0, 0.25), 0 4px 16px rgba(0, 0, 0, 0.15);
  overflow: hidden;
  z-index: 50;
}

.dropdown-search-row {
  padding: 10px 16px;
  border-bottom: 1px solid var(--border-subtle);
}

.dropdown-search {
  width: 100%;
}

.case-list {
  max-height: 320px;
  overflow-y: auto;
  padding: 6px;
}

.case-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.15s ease;
}

.case-row:hover {
  background: var(--hover-bg);
}

.case-row.is-active {
  background: var(--accent-soft);
}

.case-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.dot-pass { background: var(--success); }
.dot-fail { background: var(--danger); }
.dot-pending { background: var(--warning); }
.dot-running { background: var(--accent); }
.dot-unknown { background: #f59e0b; }

.case-idx {
  font-size: 12px;
  color: var(--accent);
  font-weight: 600;
  flex-shrink: 0;
}

.case-name {
  font-size: 13px;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
  min-width: 0;
}

.case-dur {
  font-size: 12px;
  color: var(--text-muted);
  flex-shrink: 0;
}

.case-tag {
  flex-shrink: 0;
}

.batch-empty {
  padding: 24px;
  text-align: center;
  color: var(--text-muted);
  font-size: 13px;
}

.case-ann-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.case-ann-dot.ann-pass { background: var(--success); }
.case-ann-dot.ann-fail { background: var(--danger); }

.dropdown-enter-active,
.dropdown-leave-active {
  transition: all 0.2s ease;
}
.dropdown-enter-from,
.dropdown-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}

.case-label {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.2px;
  white-space: nowrap;
  line-height: 1;
}

.case-num {
  font-size: 15px;
  font-weight: 600;
  color: var(--accent);
  line-height: 1;
}

.case-desc {
  font-size: 13px;
  color: var(--text-muted);
  line-height: 1.4;
  min-width: 0;
  flex: 1;
  max-height: 4.2em;
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  word-break: break-all;
}

.main-content {
  flex: 1;
  overflow: auto;
  padding: 24px 28px;
  position: relative;
}

.follow-latest-btn {
  position: absolute;
  bottom: 16px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: var(--accent);
  color: #fff;
  border: none;
  border-radius: 20px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  transition: all 0.2s ease;
  z-index: 10;
}

.follow-latest-btn:hover {
  background: var(--accent-hover);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
  transform: translateX(-50%) translateY(-2px);
}

.follow-latest-btn:active {
  transform: translateX(-50%) translateY(0);
}

.auto-follow-indicator {
  position: absolute;
  bottom: 16px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
  background: rgba(59, 130, 246, 0.1);
  color: var(--accent);
  border: 1px solid var(--accent);
  border-radius: 20px;
  font-size: 12px;
  font-weight: 500;
  z-index: 10;
}

.follow-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
  animation: pulse 1.5s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 1; }
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.running-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 72px 32px;
  color: var(--text-muted);
}

.running-visual {
  width: 56px;
  height: 56px;
  border-radius: 16px;
  background: var(--accent-soft);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 20px;
}

.running-visual .icon-spin {
  color: var(--accent);
}

.running-text {
  font-size: 15px;
  font-weight: 500;
  color: var(--text-primary);
  margin: 0 0 6px;
}

.running-hint {
  font-size: 13px;
  color: var(--text-muted);
  margin: 0;
}

.icon-spin {
  animation: spin 1s linear infinite;
}
@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.preview-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.85);
  z-index: 9999;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.preview-close {
  position: fixed;
  top: 20px;
  right: 24px;
  width: 40px;
  height: 40px;
  border: none;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  z-index: 10001;
  transition: background 0.2s;
}
.preview-close:hover {
  background: rgba(255, 255, 255, 0.25);
}
.preview-img-container {
  position: relative;
  max-width: 90vw;
  max-height: 90vh;
  cursor: default;
}
.preview-img {
  max-width: 90vw;
  max-height: 90vh;
  object-fit: contain;
  border-radius: 8px;
  display: block;
}
.preview-marker {
  position: absolute;
  transform: translate(-50%, -50%);
  pointer-events: none;
  z-index: 2;
}
.preview-marker-click {
  width: 28px;
  height: 28px;
}
.preview-marker-ring {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  border: 2.5px solid #ef4444;
  animation: preview-pulse 1.8s ease-in-out infinite;
}
.preview-marker-dot {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #ef4444;
  transform: translate(-50%, -50%);
  box-shadow: 0 0 8px rgba(239, 68, 68, 0.6);
}
@keyframes preview-pulse {
  0%, 100% { transform: scale(1); opacity: 1; }
  50% { transform: scale(1.6); opacity: 0.3; }
}
.preview-swipe-label {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  font-size: 13px;
  font-weight: 700;
  color: #fff;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.35);
}
.preview-swipe-label-start {
  background: #10b981;
}
.preview-swipe-label-end {
  background: #f59e0b;
}
.preview-swipe-line {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 1;
}
</style>
