<script setup lang="ts">
import { useI18n } from 'vue-i18n'


defineProps<{
  scenarioName: string
  taskId: string
  liveStatus: string
  connected: boolean
  statusLabel: string
  statusStyle: { bg: string; text: string }
  canResume: boolean
  resuming: boolean
  hasTestControls: boolean
  hasTestExecution: boolean
}>()

const emit = defineEmits<{
  refresh: []
  intents: []
  report: []
  execution: []
  resume: []
  cancel: []
}>()

const { t } = useI18n()
</script>

<template>
  <header
    class="task-header"
    :class="{ 'is-running': connected && liveStatus === 'running' }"
    data-testid="task-header-actions"
  >
    <div class="header-left">
      <h3>{{ scenarioName }}</h3>
      <span
        class="status-badge"
        :style="{
          backgroundColor: statusStyle.bg,
          color: statusStyle.text,
        }"
      >{{ statusLabel }}</span>
      <span class="task-id">{{ taskId }}</span>
      <span v-if="connected && liveStatus === 'running'" class="live-badge">
        <span class="live-dot" />{{ t('common.live') }}
      </span>
      <span
        v-else-if="!connected && liveStatus === 'running'"
        class="connection-state reconnecting"
      >{{ t('common.reconnecting') }}</span>
      <span v-else class="connection-state">{{ t('common.offline') }}</span>
    </div>

    <nav class="header-actions">
      <button
        type="button"
        class="icon-button"
        data-action="refresh"
        :title="t('common.refresh')"
        @click="emit('refresh')"
      >↻</button>
      <template v-if="hasTestControls">
        <button type="button" data-action="intents" @click="emit('intents')">
          {{ t('pipelineRun.testCases') }}
        </button>
        <button type="button" data-action="report" @click="emit('report')">
          {{ t('testReport.title') }}
        </button>
        <button
          v-if="hasTestExecution"
          type="button"
          class="primary"
          data-action="execution"
          @click="emit('execution')"
        >{{ t('testExecution.title') }}</button>
      </template>
      <button
        v-if="canResume"
        type="button"
        class="primary"
        data-action="resume"
        :disabled="resuming"
        @click="emit('resume')"
      >{{ t('pipelineRun.fromFailedResume') }}</button>
      <button
        v-if="liveStatus === 'running' || liveStatus === 'created'"
        type="button"
        class="danger"
        data-action="cancel"
        @click="emit('cancel')"
      >{{ t('common.cancel') }}</button>
    </nav>
  </header>
</template>

<style scoped>
.task-header { position:relative; display:flex; flex-shrink:0; align-items:center; justify-content:space-between; gap:16px; height:48px; padding:0 24px; border-bottom:1px solid var(--border-subtle); background:#fff; }
.task-header.is-running::after { content:''; position:absolute; right:0; bottom:0; left:0; height:2px; background:linear-gradient(90deg,transparent,var(--accent-cyan),var(--accent-green),var(--accent-cyan),transparent); background-size:200% 100%; animation:flow 3s linear infinite; }
@keyframes flow { from { background-position:100% 0; } to { background-position:-100% 0; } }
.header-left,.header-actions { display:flex; min-width:0; align-items:center; gap:10px; }
.header-left h3 { max-width:360px; overflow:hidden; color:var(--text-primary); font-size:15px; font-weight:600; text-overflow:ellipsis; white-space:nowrap; }
.status-badge { flex-shrink:0; border-radius:6px; padding:2px 10px; font-size:11px; font-weight:500; }
.task-id,.connection-state { flex-shrink:0; color:var(--text-muted); font-family:monospace; font-size:11px; }
.connection-state.reconnecting { color:var(--accent-orange); }
.live-badge { display:inline-flex; align-items:center; gap:4px; border-radius:10px; padding:2px 8px; background:rgba(52,199,89,.12); color:var(--accent-green); font-size:11px; font-weight:600; }
.live-dot { width:6px; height:6px; border-radius:50%; background:var(--accent-green); }
.header-actions { overflow-x:auto; }
.header-actions button { flex-shrink:0; min-height:28px; border:1px solid var(--border-subtle); border-radius:7px; padding:0 12px; color:var(--text-secondary); font-size:12px; }
.header-actions button:hover { background:var(--bg-hover); }
.header-actions .icon-button { width:30px; padding:0; font-size:17px; }
.header-actions .primary { border-color:var(--accent-blue); background:var(--accent-blue); color:#fff; }
.header-actions .primary:hover { background:var(--accent-blue-hover); border-color:var(--accent-blue-hover); }
.header-actions .primary:active { background:var(--accent-blue-active); border-color:var(--accent-blue-active); }
.header-actions .danger { border-color:rgba(239,68,68,.4); color:var(--accent-red); }
.header-actions .danger:hover { background:rgba(245,63,63,.1); border-color:var(--accent-red); }
.header-actions button:disabled { cursor:not-allowed; opacity:.55; }
@media (max-width: 800px) { .task-id { display:none; } .task-header { padding:0 12px; } }
</style>
