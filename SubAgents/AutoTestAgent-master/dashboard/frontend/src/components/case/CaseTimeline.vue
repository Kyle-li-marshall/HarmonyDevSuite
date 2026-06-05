<template>
  <div :class="['timeline', finalResult ? (resultState === 'pass' ? 'timeline-success' : resultState === 'unknown' ? 'timeline-unknown' : 'timeline-fail') : '']">
    <!-- 任务输入 -->
    <div class="tl-item" data-step="task">
      <div class="tl-rail">
        <span class="tl-node tl-node-task">
          <IconDocument :size="12" />
        </span>
        <span class="tl-stem"></span>
      </div>
      <div class="step-card">
        <div class="step-head">
          <span class="step-action">
            <span class="action-icon"><IconCaretRight :size="10" /></span>
            任务输入
          </span>
        </div>
        <div class="step-body">
          <div class="step-section step-info">
            <p class="step-text task-input-text">{{ caseDesc || '暂无描述' }}</p>
          </div>
        </div>
      </div>
    </div>

    <!-- 步骤循环 -->
    <div v-for="group in steps" :key="group.step" class="tl-item" :data-step="group.step">
      <div class="tl-rail">
        <span class="tl-node">{{ group.step }}</span>
        <span class="tl-stem"></span>
      </div>

      <div class="step-card">
        <div class="step-head">
          <span v-if="group.toolCall" class="step-action">
            <span class="action-icon">
              <IconCaretRight :size="10" />
            </span>
            {{ toolLabel(group.toolCall) }}
          </span>
          <span v-else class="step-observe">观察</span>
          <span v-if="group.toolCall?.data?.arguments?.log" class="step-log-hint">
            {{ group.toolCall.data.arguments.log }}
          </span>
          <span v-if="getStepTimeInfo(group)" class="step-time-info">
            <span v-if="getStepTimeInfo(group)?.think" class="step-duration step-duration-think">思考 <span class="font-mono">{{ getStepTimeInfo(group)?.think }}</span></span>
            <span v-if="getStepTimeInfo(group)?.exec" class="step-duration step-duration-exec">执行 <span class="font-mono">{{ getStepTimeInfo(group)?.exec }}</span></span>
            <span v-if="formatTokenBadge(group)" class="step-duration step-duration-token" :title="formatTokenBadge(group)!.tooltip">Token <span class="font-mono">{{ formatTokenBadge(group)!.display }}</span></span>
            <span class="step-timestamp font-mono">{{ getStepTimeInfo(group)?.time }}</span>
          </span>
          <button class="api-indicator" title="查看 API 录制记录" @click.stop="$emit('viewApiRecord', group.step)">
            API
          </button>
        </div>

        <div :class="['step-body', hasScreenshots(group) ? 'step-split' : '']">
          <div v-if="group.thinking || (group.observation?.content && group.observation.content !== 'Current Screen Observation')" class="step-section step-info">
            <p v-if="group.thinking" class="step-text thinking-text">{{ group.thinking.content }}</p>
            <p v-if="group.observation?.content && group.observation.content !== 'Current Screen Observation'" class="step-text">{{ group.observation.content }}</p>
          </div>

          <div v-if="hasScreenshots(group) || group.toolCall?.data?.arguments || group.toolEnd?.data?.result" class="step-right">
            <div v-if="group.toolCall?.data?.arguments || group.toolEnd?.data?.result" class="step-section step-tool-info">
              <div v-if="group.toolCall?.data?.arguments" class="tool-args">
                <span class="tool-label">参数</span>
                <code class="tool-code font-mono">{{ formatArgs(group.toolCall.data.arguments) }}</code>
              </div>
              <div v-if="group.toolEnd?.data?.result" class="tool-result">
                <span class="tool-label">返回</span>
                <code class="tool-code font-mono">{{ formatResult(group.toolEnd.data.result) }}</code>
              </div>
            </div>

            <div v-if="hasScreenshots(group)" class="step-section step-screenshots">
              <div v-if="group.observationScreenshot" class="ss-item">
                <span class="ss-label">观察</span>
                <img v-if="!isImageFailed(group.observationScreenshot)" :src="group.observationScreenshot" class="ss-img" :style="{ height: screenshotHeight + 'px' }"
                  @click="$emit('previewImage', group.observationScreenshot!)" @error="$emit('handleImgError', group.observationScreenshot)" loading="lazy" />
                <div v-else class="img-placeholder">截图不可用</div>
              </div>
              <div v-if="group.beforeScreenshot" class="ss-item">
                <span class="ss-label">操作前</span>
                <div v-if="!isImageFailed(group.beforeScreenshot)" class="ss-img-wrap" :style="{ height: screenshotHeight + 'px' }">
                  <img :src="group.beforeScreenshot" class="ss-img" :style="{ height: screenshotHeight + 'px' }"
                    @click="$emit('previewImage', group.beforeScreenshot!, group)" @error="$emit('handleImgError', group.beforeScreenshot)" loading="lazy" />
                  <div v-if="group.clickPoint" class="marker marker-click"
                    :style="{ left: (group.clickPoint[0] * 100) + '%', top: (group.clickPoint[1] * 100) + '%' }">
                    <span class="marker-ring"></span>
                    <span class="marker-dot"></span>
                  </div>
                  <template v-if="group.swipeStart && group.swipeEnd">
                    <div class="marker marker-swipe-start"
                      :style="{ left: (group.swipeStart[0] * 100) + '%', top: (group.swipeStart[1] * 100) + '%' }">
                      <span class="swipe-label swipe-label-start">起</span>
                    </div>
                    <div class="marker marker-swipe-end"
                      :style="{ left: (group.swipeEnd[0] * 100) + '%', top: (group.swipeEnd[1] * 100) + '%' }">
                      <span class="swipe-label swipe-label-end">终</span>
                    </div>
                    <svg class="swipe-line-svg" viewBox="0 0 100 100" preserveAspectRatio="none">
                      <defs>
                        <marker :id="'arrow-' + group.step" markerWidth="4" markerHeight="4" refX="3" refY="2" orient="auto">
                          <path d="M0,0 L4,2 L0,4 Z" fill="#10b981" />
                        </marker>
                      </defs>
                      <line :x1="group.swipeStart[0] * 100" :y1="group.swipeStart[1] * 100"
                            :x2="group.swipeEnd[0] * 100" :y2="group.swipeEnd[1] * 100"
                            stroke="#10b981" stroke-width="0.8" :marker-end="`url(#arrow-${group.step})`" />
                    </svg>
                  </template>
                </div>
                <div v-else class="img-placeholder">截图不可用</div>
              </div>
              <div v-if="group.afterScreenshot" class="ss-item">
                <span class="ss-label">操作后</span>
                <img v-if="!isImageFailed(group.afterScreenshot)" :src="group.afterScreenshot" class="ss-img" :style="{ height: screenshotHeight + 'px' }"
                  @click="$emit('previewImage', group.afterScreenshot!)" @error="$emit('handleImgError', group.afterScreenshot)" loading="lazy" />
                <div v-else class="img-placeholder">截图不可用</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 最终结果 -->
    <div v-if="finalResult" class="tl-item tl-final" data-step="final">
      <div class="tl-rail">
        <span :class="['tl-node-final', resultState === 'pass' ? 'node-ok' : resultState === 'unknown' ? 'node-unknown' : 'node-fail']">
          <IconCheck v-if="resultState === 'pass'" :size="13" />
          <IconWarning v-else-if="resultState === 'unknown'" :size="13" />
          <IconClose v-else :size="13" />
        </span>
      </div>
      <div :class="['final-card', resultState === 'pass' ? 'final-ok' : resultState === 'unknown' ? 'final-unknown' : 'final-err']">
        <div class="final-head">
          <span class="final-label">最终结果</span>
          <UiTag :type="resultState === 'pass' ? 'success' : resultState === 'unknown' ? 'warning' : 'danger'" size="small" effect="dark">{{ resultState === 'pass' ? '通过' : resultState === 'unknown' ? '未知' : '失败' }}</UiTag>
        </div>
        <p class="final-content">{{ finalResult }}</p>
        <div v-if="lastObservation" class="final-ss">
          <img v-if="!isImageFailed(lastObservation)" :src="lastObservation" class="ss-img" :style="{ height: screenshotHeight + 'px' }"
            @click="$emit('previewImage', lastObservation!)" @error="$emit('handleImgError', lastObservation)" loading="lazy" />
          <div v-else class="img-placeholder">截图不可用</div>
        </div>
      </div>
    </div>

    <!-- 执行中提示 -->
    <div v-if="isRunning" class="tl-item tl-running-hint">
      <div class="tl-rail">
        <span class="tl-node-running">
          <IconLoading :size="10" class="icon-spin" />
        </span>
      </div>
      <div class="running-hint-card">
        <span class="running-hint-text">执行中...</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { IconLoading, IconCaretRight, IconCheck, IconClose, IconDocument, IconWarning, UiTag } from '@/ui'
import type { ReportEvent, StepToken } from '@/types'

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
  steps: StepGroup[]
  isRunning: boolean
  resultState: 'pass' | 'fail' | 'unknown'
  finalResult: string | null
  lastObservation: string | null
  caseDesc?: string
  screenshotHeight: number
  isImageFailed: (url: string) => boolean
  stepTokens?: StepToken[]
}>()

defineEmits<{
  'previewImage': [url: string, group?: StepGroup]
  'handleImgError': [url: string]
  'viewApiRecord': [stepNumber: number]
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

function formatResult(result: string | Record<string, any>): string {
  if (typeof result === 'string') {
    try { const obj = JSON.parse(result); return JSON.stringify(obj, null, 2) } catch { return result }
  }
  return JSON.stringify(result, null, 2)
}

function formatArgs(args: Record<string, any>): string {
  const filtered = { ...args }
  delete filtered.log
  if (Object.keys(filtered).length === 0) return ''
  return JSON.stringify(filtered, null, 2)
}

function getStepTimestamp(group: StepGroup): number | null {
  const ev = group.toolStart || group.toolCall || group.observation
  if (!ev?.timestamp) return null
  try { return new Date(ev.timestamp).getTime() } catch { return null }
}

function formatDuration(ms: number): string {
  if (ms < 0) ms = 0
  if (ms < 1000) return `${ms}ms`
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`
  const mins = Math.floor(ms / 60000)
  const secs = Math.round((ms % 60000) / 1000)
  return `${mins}m${secs}s`
}

function parseTimestamp(ev?: ReportEvent): number | null {
  if (!ev?.timestamp) return null
  try { return new Date(ev.timestamp).getTime() } catch { return null }
}

const stepDurations = computed(() => {
  const durations: Map<number, { think: string; exec: string }> = new Map()
  
  for (const group of props.steps) {
    const obsTime = parseTimestamp(group.observation)
    const toolStartTime = parseTimestamp(group.toolStart)
    const toolEndTime = parseTimestamp(group.toolEnd)
    
    let think = ''
    let exec = ''
    
    if (obsTime !== null && toolStartTime !== null) {
      think = formatDuration(toolStartTime - obsTime)
    }
    
    if (toolStartTime !== null && toolEndTime !== null) {
      exec = formatDuration(toolEndTime - toolStartTime)
    }
    
    durations.set(group.step, { think, exec })
  }
  
  return durations
})

function formatStepTime(group: StepGroup): string {
  const ev = group.toolStart || group.toolCall || group.observation
  if (!ev?.timestamp) return ''
  try {
    const time = new Date(ev.timestamp).toLocaleTimeString('zh-CN', { hour12: false })
    const duration = stepDurations.value.get(group.step) || ''
    return duration ? `${time} · ${duration}` : time
  } catch { return '' }
}

function getStepTimeInfo(group: StepGroup): { time: string; think: string; exec: string } | null {
  const ev = group.toolStart || group.toolCall || group.observation
  if (!ev?.timestamp) return null
  try {
    const time = new Date(ev.timestamp).toLocaleTimeString('zh-CN', { hour12: false })
    const d = stepDurations.value.get(group.step) || { think: '', exec: '' }
    return { time, think: d.think, exec: d.exec }
  } catch { return null }
}

function hasScreenshots(group: StepGroup): boolean {
  return !!(group.beforeScreenshot || group.afterScreenshot || group.observationScreenshot)
}

const stepTokensMap = computed(() => {
  const map = new Map<number, StepToken>()
  if (!props.stepTokens) return map
  for (const st of props.stepTokens) {
    map.set(st.step, st)
  }
  return map
})

function formatTokenBadge(group: StepGroup): { display: string; tooltip: string } | null {
  const st = stepTokensMap.value.get(group.step)
  if (!st) return null
  const total = st.total_tokens
  const display = total >= 1000 ? `${(total / 1000).toFixed(1)}K` : String(total)
  const parts = [`输入: ${st.input_tokens}`, `输出: ${st.output_tokens}`]
  if (st.cached_tokens > 0) parts.push(`缓存: ${st.cached_tokens}`)
  return { display, tooltip: parts.join(' | ') }
}
</script>

<style scoped>
.timeline {
  display: flex;
  flex-direction: column;
}

.tl-item {
  display: flex;
  gap: 16px;
}

.tl-rail {
  display: flex;
  flex-direction: column;
  align-items: center;
  flex-shrink: 0;
  width: 30px;
}

.tl-node {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--accent);
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 2px 8px rgba(79, 110, 247, 0.25);
  position: relative;
  z-index: 1;
}

.tl-stem {
  width: 2px;
  flex: 1;
  min-height: 20px;
  background: linear-gradient(to bottom, color-mix(in srgb, var(--accent) 30%, transparent), var(--border-subtle));
}

.tl-item:last-child .tl-stem {
  display: none;
}

.step-card {
  flex: 1;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  overflow: hidden;
  margin-bottom: 16px;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.step-card:hover {
  border-color: color-mix(in srgb, var(--accent) 25%, var(--border-subtle));
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.04);
}

.step-head {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 18px;
  background: linear-gradient(to bottom, var(--bg), color-mix(in srgb, var(--bg) 60%, var(--card-bg)));
  border-bottom: 1px solid var(--border-subtle);
}

.api-indicator {
  margin-left: auto;
  padding: 2px 8px;
  font-size: 11px;
  font-family: 'SF Mono', 'Fira Code', 'Consolas', monospace;
  font-weight: 600;
  border: 1px solid var(--border-subtle);
  border-radius: 4px;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.15s;
}
.api-indicator:hover {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent);
}

.step-action {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}

.action-icon {
  width: 20px;
  height: 20px;
  border-radius: 5px;
  background: var(--accent-soft);
  color: var(--accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.step-observe {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-muted);
  padding-left: 2px;
}

.step-log-hint {
  font-size: 13px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 220px;
}

.step-time {
  margin-left: auto;
  font-size: 12px;
  color: var(--text-muted);
  flex-shrink: 0;
}

.step-time-info {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.step-timestamp {
  font-size: 12px;
  color: var(--text-muted);
}

.step-duration {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 10px;
}

.step-duration-think {
  color: var(--accent);
  background: var(--accent-soft);
}

.step-duration-exec {
  color: var(--success);
  background: rgba(45, 164, 78, 0.1);
}

.step-duration-token {
  color: #d97706;
  background: rgba(217, 119, 6, 0.1);
  cursor: default;
}

.step-body {
  padding: 14px 18px;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 12px;
  width: 100%;
}

.step-split {
  flex-direction: row;
  gap: 24px;
}

.step-section {
  background: var(--bg);
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  padding: 12px 14px;
  width: 100%;
}

.step-info {
  flex: 1;
  min-width: 0;
  align-self: stretch;
}

.step-right {
  display: flex;
  flex-direction: column;
  gap: 12px;
  flex-shrink: 0;
}

.step-text {
  font-size: 14px;
  color: var(--text-primary);
  white-space: pre-wrap;
  line-height: 1.65;
  margin: 0 0 12px;
}

.task-input-text {
  white-space: normal;
}

.step-text:last-child {
  margin-bottom: 0;
}

.thinking-text {
  color: var(--text-muted);
  padding-left: 12px;
  border-left: 2px solid var(--border-subtle);
}

.step-tool-info {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.tool-args, .tool-result {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 12px;
}

.tool-label {
  color: var(--text-muted);
  font-weight: 600;
  flex-shrink: 0;
}

.tool-code {
  color: var(--text-primary);
  white-space: pre-wrap;
  word-break: break-all;
  font-size: 11px;
  line-height: 1.5;
}

.step-screenshots {
  display: flex;
  gap: 12px;
}

.ss-item {
  flex-shrink: 0;
}

.ss-label {
  display: block;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.4px;
  margin-bottom: 6px;
}

.ss-img {
  width: auto;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  cursor: pointer;
  transition: all 0.2s ease;
  object-fit: contain;
  background: rgba(0, 0, 0, 0.02);
}

.ss-img:hover {
  border-color: var(--accent);
  box-shadow: 0 6px 20px rgba(79, 110, 247, 0.12);
  transform: translateY(-2px);
}

.img-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 80px;
  width: 60px;
  border-radius: 10px;
  border: 1px dashed var(--border-subtle);
  background: var(--bg);
  color: var(--text-muted);
  font-size: 12px;
}

.ss-img-wrap {
  position: relative;
  display: inline-block;
  overflow: hidden;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  cursor: pointer;
  transition: all 0.2s ease;
  background: rgba(0, 0, 0, 0.02);
}
.ss-img-wrap:hover {
  border-color: var(--accent);
  box-shadow: 0 6px 20px rgba(79, 110, 247, 0.12);
  transform: translateY(-2px);
}
.ss-img-wrap .ss-img {
  border: none;
  border-radius: 0;
  display: block;
}
.marker {
  position: absolute;
  transform: translate(-50%, -50%);
  pointer-events: none;
  z-index: 2;
}
.marker-click {
  width: 20px;
  height: 20px;
}
.marker-ring {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  border: 2px solid #ef4444;
  animation: marker-pulse 1.8s ease-in-out infinite;
}
.marker-dot {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #ef4444;
  transform: translate(-50%, -50%);
  box-shadow: 0 0 6px rgba(239, 68, 68, 0.5);
}
@keyframes marker-pulse {
  0%, 100% { transform: scale(1); opacity: 1; }
  50% { transform: scale(1.5); opacity: 0.4; }
}
.swipe-label {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  font-size: 10px;
  font-weight: 700;
  color: #fff;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
}
.swipe-label-start {
  background: #10b981;
}
.swipe-label-end {
  background: #f59e0b;
}
.swipe-line-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 1;
}

.tl-final {
  margin-top: 8px;
}

.tl-running-hint {
  margin-bottom: 8px;
}
.tl-node-running {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--accent);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  flex-shrink: 0;
}
.running-hint-card {
  flex: 1;
  padding: 8px 14px;
  background: rgba(79, 110, 247, 0.06);
  border: 1px dashed rgba(79, 110, 247, 0.25);
  border-radius: 10px;
}
.running-hint-text {
  font-size: 13px;
  color: var(--accent);
  font-weight: 500;
}

.tl-node-task {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  flex-shrink: 0;
  background: var(--accent);
  box-shadow: 0 2px 10px rgba(79, 110, 247, 0.3);
}

.tl-node-final {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  flex-shrink: 0;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.12);
}

.node-ok {
  background: var(--success);
  box-shadow: 0 2px 10px rgba(45, 164, 78, 0.3);
}
.node-fail {
  background: var(--danger);
  box-shadow: 0 2px 10px rgba(207, 34, 46, 0.3);
}
.node-unknown {
  background: var(--warning);
  box-shadow: 0 2px 10px rgba(212, 167, 44, 0.3);
}

.timeline-success .tl-node {
  background: var(--success);
  box-shadow: 0 2px 8px rgba(45, 164, 78, 0.25);
}
.timeline-success .tl-stem {
  background: linear-gradient(to bottom, rgba(45, 164, 78, 0.3), var(--border-subtle));
}
.timeline-success .tl-node-task {
  background: var(--success);
  box-shadow: 0 2px 10px rgba(45, 164, 78, 0.3);
}
.timeline-fail .tl-node {
  background: var(--danger);
  box-shadow: 0 2px 8px rgba(207, 34, 46, 0.25);
}
.timeline-fail .tl-stem {
  background: linear-gradient(to bottom, rgba(207, 34, 46, 0.3), var(--border-subtle));
}
.timeline-fail .tl-node-task {
  background: var(--danger);
  box-shadow: 0 2px 10px rgba(207, 34, 46, 0.3);
}
.timeline-unknown .tl-node {
  background: var(--warning);
  box-shadow: 0 2px 8px rgba(212, 167, 44, 0.25);
}
.timeline-unknown .tl-stem {
  background: linear-gradient(to bottom, rgba(212, 167, 44, 0.3), var(--border-subtle));
}
.timeline-unknown .tl-node-task {
  background: var(--warning);
  box-shadow: 0 2px 10px rgba(212, 167, 44, 0.3);
}

.final-card {
  flex: 1;
  border-radius: 12px;
  padding: 18px 20px;
  border: 1px solid var(--border-subtle);
  background: var(--card-bg);
}

.final-ok {
  border-color: rgba(45, 164, 78, 0.2);
  background: linear-gradient(135deg, rgba(45, 164, 78, 0.03), var(--card-bg));
}

.final-err {
  border-color: rgba(207, 34, 46, 0.2);
  background: linear-gradient(135deg, rgba(207, 34, 46, 0.03), var(--card-bg));
}
.final-unknown {
  border-color: rgba(212, 167, 44, 0.2);
  background: linear-gradient(135deg, rgba(212, 167, 44, 0.03), var(--card-bg));
}

.final-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.final-label {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.6px;
  margin: 0;
}

.final-content {
  font-size: 15px;
  color: var(--text-primary);
  white-space: pre-wrap;
  line-height: 1.65;
  margin: 0;
}

.final-ss {
  margin-top: 12px;
}

.icon-spin {
  animation: spin 1s linear infinite;
}
@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
