<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'


export type TaskWorkspaceTab =
  | 'log'
  | 'event'
  | 'trace'
  | 'agent'
  | 'gate'
  | 'skill'
  | 'test-report'
  | 'artifact'

const props = defineProps<{
  activeTab: TaskWorkspaceTab
  unreadLogs: number
  activeNodeId: string | null
  autoScroll: boolean
  showSidebar: boolean
  sidebarCollapsed: boolean
  showTestReport?: boolean
  agentName?: string
}>()

const emit = defineEmits<{
  'update:activeTab': [value: TaskWorkspaceTab]
  'update:autoScroll': [value: boolean]
  'update:sidebarCollapsed': [value: boolean]
}>()

const { t } = useI18n()
const sidebarWidth = ref(420)
let resizing = false

const allTabs: Array<{ id: TaskWorkspaceTab; label: string }> = [
  { id: 'log', label: 'pipelineRun.logOutput' },
  { id: 'event', label: 'pipelineRun.events' },
  { id: 'trace', label: 'pipelineRun.trace' },
  { id: 'agent', label: 'pipelineRun.subagents' },
  { id: 'gate', label: 'pipelineRun.gates' },
  { id: 'skill', label: 'pipelineRun.skills' },
  { id: 'test-report', label: 'pipelineRun.testReport' },
  { id: 'artifact', label: 'pipelineRun.artifacts' },
]

const tabs = computed(() => allTabs.filter(tab => (
  tab.id !== 'test-report' || props.showTestReport
)))

function resize(event: MouseEvent): void {
  if (!resizing) return
  sidebarWidth.value = Math.min(
    Math.max(sidebarWidth.value - event.movementX, 300),
    680,
  )
}

function stopResize(): void {
  resizing = false
  window.removeEventListener('mousemove', resize)
  window.removeEventListener('mouseup', stopResize)
}

function startResize(event: MouseEvent): void {
  event.preventDefault()
  resizing = true
  window.addEventListener('mousemove', resize)
  window.addEventListener('mouseup', stopResize)
}

onUnmounted(stopResize)
</script>

<template>
  <section class="task-workspace" data-testid="task-workspace">
    <div class="workspace-main">
      <nav class="workspace-tabs">
        <div class="tab-list">
          <button
            v-for="tab in tabs"
            :key="tab.id"
            type="button"
            :data-tab="tab.id"
            :class="{ active: activeTab === tab.id }"
            @click="emit('update:activeTab', tab.id)"
          >
            {{ t(tab.label) }}
            <span
              v-if="tab.id === 'log' && unreadLogs > 0 && activeTab !== 'log'"
              class="badge"
            >{{ unreadLogs > 99 ? '99+' : unreadLogs }}</span>
          </button>
        </div>
        <div class="workspace-context">
          <span
            v-if="agentName"
            class="agent-badge"
            data-testid="task-agent-badge"
          >
            <span class="agent-dot" />
            {{ t('pipelineRun.executionAgent') }} · {{ agentName }}
          </span>
          <div v-if="activeTab === 'log'" class="log-controls">
            <span>{{ activeNodeId || t('pipeline.selectNode') }}</span>
            <label>
              <input
                type="checkbox"
                :checked="autoScroll"
                @change="emit(
                  'update:autoScroll',
                  ($event.target as HTMLInputElement).checked,
                )"
              />
              {{ t('pipeline.autoScroll') }}
            </label>
          </div>
        </div>
      </nav>
      <div class="workspace-content">
        <slot />
      </div>
    </div>

    <aside
      v-if="showSidebar && !sidebarCollapsed"
      class="workspace-sidebar"
      :style="{ width: `${sidebarWidth}px` }"
    >
      <div
        class="sidebar-resizer"
        role="separator"
        aria-orientation="vertical"
        @mousedown="startResize"
      />
      <slot name="sidebar" />
      <button
        type="button"
        class="collapse"
        :title="t('pipelineRun.sidebarCollapse')"
        @click="emit('update:sidebarCollapsed', true)"
      >›</button>
    </aside>
    <button
      v-else-if="showSidebar"
      type="button"
      class="sidebar-rail"
      :title="t('pipelineRun.sidebarExpand')"
      @click="emit('update:sidebarCollapsed', false)"
    >‹</button>
  </section>
</template>

<style scoped>
.task-workspace { position:relative; display:flex; min-height:600px; height:100vh; }
.workspace-main { display:flex; min-width:0; flex:1; flex-direction:column; }
.workspace-tabs { display:flex; flex-shrink:0; align-items:center; justify-content:space-between; border-bottom:1px solid rgba(255,255,255,.05); background:#1e1e2e; }
.tab-list { display:flex; }
.tab-list button { position:relative; border-bottom:2px solid transparent; padding:8px 16px; color:rgba(255,255,255,.4); font-size:12px; font-weight:500; }
.tab-list button:hover { color:rgba(255,255,255,.7); }
.tab-list button.active { border-bottom-color:#00d2ff; color:#00d2ff; }
.badge { margin-left:5px; border-radius:8px; padding:1px 5px; background:#ef4444; color:#fff; font-size:9px; }
.workspace-context { display:flex; align-items:center; gap:14px; padding-right:16px; }
.agent-badge { display:inline-flex; align-items:center; gap:6px; border:1px solid rgba(0,210,255,.24); border-radius:999px; padding:4px 9px; background:rgba(0,210,255,.08); color:rgba(255,255,255,.72); font-size:11px; white-space:nowrap; }
.agent-dot { width:6px; height:6px; border-radius:999px; background:#00d2ff; box-shadow:0 0 7px rgba(0,210,255,.65); }
.log-controls { display:flex; align-items:center; gap:12px; padding-right:16px; color:rgba(255,255,255,.55); font-size:12px; }
.log-controls > span { color:#00d2ff; font-family:monospace; }
.log-controls label { display:flex; align-items:center; gap:5px; }
.workspace-content { display:flex; min-height:0; flex:1; flex-direction:column; }
.workspace-sidebar { position:relative; display:flex; flex-shrink:0; flex-direction:column; overflow:hidden; border-left:1px solid var(--border-subtle); background:#fff; }
.sidebar-resizer { position:absolute; z-index:3; top:0; bottom:0; left:-3px; width:7px; cursor:col-resize; }
.collapse { position:absolute; top:8px; left:8px; z-index:4; width:24px; height:24px; border-radius:6px; background:rgba(255,255,255,.92); color:var(--text-muted); }
.sidebar-rail { width:36px; flex-shrink:0; border-left:1px solid var(--border-subtle); background:#fff; color:var(--text-muted); }
</style>
