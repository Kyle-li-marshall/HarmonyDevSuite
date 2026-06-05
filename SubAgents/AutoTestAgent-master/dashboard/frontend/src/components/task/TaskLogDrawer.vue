<template>
  <Teleport to="body">
    <Transition name="log-fade">
      <div v-if="modelValue" class="log-mask" @click="$emit('update:modelValue', false)"></div>
    </Transition>
    <Transition name="log-slide">
      <div v-if="modelValue" class="log-drawer">
        <div class="log-drawer-header">
          <span class="log-drawer-title">执行日志</span>
          <div class="log-search-bar">
            <input
              v-model="searchQuery"
              type="text"
              placeholder="搜索..."
              class="log-search-input"
              @keyup.enter="searchNext"
            />
            <template v-if="searchQuery">
              <span class="log-search-count">{{ matchIndex }}/{{ matchTotal }}</span>
              <button class="log-search-nav" @click="searchPrev" title="上一条">
                <IconArrowLeft :size="12" />
              </button>
              <button class="log-search-nav" @click="searchNext" title="下一条">
                <IconArrowLeft :size="12" style="transform: rotate(180deg)" />
              </button>
            </template>
          </div>
          <button class="log-drawer-close" @click="$emit('update:modelValue', false)">
            <IconClose :size="14" />
          </button>
        </div>
        <div ref="containerRef" class="log-drawer-content">
          <template v-if="parsedLogs.length > 0">
            <div
              v-for="(line, i) in parsedLogs"
              :key="i"
              :ref="el => setLogLineRef(el, i)"
              :class="['log-line', `log-${line.level}`, { 'log-line-match': matchIndices.has(i), 'log-line-active': currentMatch === i }]"
            >
              <span class="log-time">{{ line.time }}</span>
              <span class="log-module">{{ line.module }}</span>
              <span class="log-level">{{ line.level }}</span>
              <span class="log-msg" v-html="highlightMsg(line.msg)"></span>
            </div>
          </template>
          <div v-else class="log-empty">等待日志数据...</div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import { IconArrowLeft, IconClose } from '@/ui'

const props = defineProps<{
  modelValue: boolean
  logContent: string
}>()

defineEmits<{
  'update:modelValue': [value: boolean]
}>()

const searchQuery = ref('')
const containerRef = ref<HTMLElement | null>(null)
const logLineRefs = new Map<number, HTMLElement>()
const currentMatch = ref<number>(-1)

interface ParsedLog {
  time: string
  module: string
  level: string
  msg: string
}

const parsedLogs = computed<ParsedLog[]>(() => {
  const text = props.logContent
  if (!text) return []
  const lines = text.split('\n')
  const result: ParsedLog[] = []
  const pattern = /^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2},\d{3})\s*-\s*([^-\s]+(?:\.[^-\s]+)*)\s*-\s*(DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL)\s*-\s*(.*)$/
  for (const line of lines) {
    const trimmed = line.trim()
    if (!trimmed) continue
    const m = trimmed.match(pattern)
    if (m) {
      result.push({ time: m[1], module: m[2], level: m[3], msg: m[4] })
    } else if (result.length > 0) {
      result[result.length - 1].msg += '\n' + trimmed
    }
  }
  return result
})

const matchIndices = computed<Set<number>>(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return new Set()
  const indices = new Set<number>()
  parsedLogs.value.forEach((l, i) => {
    if (
      l.time.toLowerCase().includes(q) ||
      l.module.toLowerCase().includes(q) ||
      l.level.toLowerCase().includes(q) ||
      l.msg.toLowerCase().includes(q)
    ) {
      indices.add(i)
    }
  })
  return indices
})

const matchTotal = computed(() => matchIndices.value.size)

const matchIndex = computed(() => {
  if (currentMatch.value < 0) return 0
  const sorted = Array.from(matchIndices.value).sort((a, b) => a - b)
  return sorted.indexOf(currentMatch.value) + 1
})

function setLogLineRef(el: any, i: number) {
  if (el) logLineRefs.set(i, el as HTMLElement)
  else logLineRefs.delete(i)
}

function scrollToIndex(idx: number) {
  nextTick(() => {
    const el = logLineRefs.get(idx)
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  })
}

function searchNext() {
  if (matchTotal.value === 0) return
  const sorted = Array.from(matchIndices.value).sort((a, b) => a - b)
  let next = sorted.findIndex(i => i > currentMatch.value)
  if (next === -1) next = 0
  currentMatch.value = sorted[next]
  scrollToIndex(currentMatch.value)
}

function searchPrev() {
  if (matchTotal.value === 0) return
  const sorted = Array.from(matchIndices.value).sort((a, b) => a - b)
  let prev = -1
  for (let i = sorted.length - 1; i >= 0; i--) {
    if (sorted[i] < currentMatch.value) { prev = i; break }
  }
  if (prev === -1) prev = sorted.length - 1
  currentMatch.value = sorted[prev]
  scrollToIndex(currentMatch.value)
}

watch(searchQuery, () => {
  currentMatch.value = -1
  if (searchQuery.value.trim()) searchNext()
})

watch(() => props.logContent, () => {
  nextTick(() => {
    if (containerRef.value) containerRef.value.scrollTop = containerRef.value.scrollHeight
  })
})

function escapeHtml(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

function highlightMsg(msg: string): string {
  const q = searchQuery.value.trim()
  if (!q) return escapeHtml(msg)
  const escaped = escapeHtml(msg)
  const qEscaped = escapeHtml(q)
  const re = new RegExp(qEscaped.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi')
  return escaped.replace(re, m => `<mark class="log-hl">${m}</mark>`)
}
</script>

<style scoped>
.log-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.3);
  z-index: 200;
}
.log-drawer {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  width: 60%;
  background: var(--card-bg);
  border-left: 1px solid var(--border-subtle);
  box-shadow: -8px 0 32px rgba(0, 0, 0, 0.08);
  z-index: 201;
  display: flex;
  flex-direction: column;
}
.log-drawer-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg);
}
.log-drawer-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}
.log-search-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
}
.log-search-input {
  width: 160px;
  height: 28px;
  padding: 0 10px;
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  background: var(--card-bg);
  color: var(--text-primary);
  font-size: 13px;
  outline: none;
}
.log-search-input:focus {
  border-color: var(--accent);
}
.log-search-count {
  font-size: 12px;
  color: var(--text-muted);
  min-width: 40px;
  text-align: center;
}
.log-search-nav {
  width: 24px;
  height: 24px;
  border: 1px solid var(--border-subtle);
  border-radius: 4px;
  background: transparent;
  color: var(--text-muted);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.log-search-nav:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.log-drawer-close {
  width: 28px;
  height: 28px;
  border: none;
  background: transparent;
  border-radius: 6px;
  color: var(--text-muted);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.log-drawer-close:hover {
  background: var(--hover-bg);
  color: var(--text-primary);
}
.log-drawer-content {
  flex: 1;
  overflow-y: auto;
  padding: 12px 16px;
  font-family: 'JetBrains Mono', 'Fira Code', monospace;
  font-size: 12px;
  line-height: 1.6;
}
.log-line {
  display: flex;
  gap: 8px;
  padding: 2px 0;
  white-space: pre-wrap;
  word-break: break-all;
}
.log-line-match {
  background: rgba(234, 179, 8, 0.15);
}
.log-line-active {
  background: rgba(234, 179, 8, 0.3);
}
.log-time {
  color: var(--text-muted);
  flex-shrink: 0;
}
.log-module {
  color: #8b5cf6;
  flex-shrink: 0;
}
.log-level {
  font-weight: 600;
  flex-shrink: 0;
  min-width: 50px;
}
.log-DEBUG .log-level { color: var(--text-muted); }
.log-INFO .log-level { color: var(--accent); }
.log-WARNING .log-level, .log-WARN .log-level { color: var(--warning); }
.log-ERROR .log-level { color: var(--danger); }
.log-CRITICAL .log-level { color: #dc2626; }
.log-msg {
  color: var(--text-primary);
  flex: 1;
}
:deep(.log-hl) {
  background: rgba(234, 179, 8, 0.4);
  padding: 0 2px;
  border-radius: 2px;
}
.log-empty {
  color: var(--text-muted);
  text-align: center;
  padding: 40px;
}
.log-fade-enter-active,
.log-fade-leave-active {
  transition: opacity 0.2s ease;
}
.log-fade-enter-from,
.log-fade-leave-to {
  opacity: 0;
}
.log-slide-enter-active,
.log-slide-leave-active {
  transition: transform 0.25s ease;
}
.log-slide-enter-from,
.log-slide-leave-to {
  transform: translateX(100%);
}
</style>
