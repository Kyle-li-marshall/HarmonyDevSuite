<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { createArtifactUrl } from '../api'
import type { TaskArtifact, TestCaseResult } from '../types'
import CaseAttributionDetail from './CaseAttributionDetail.vue'

const props = defineProps<{
  taskId: string
  nodeId: string | null
  artifacts: TaskArtifact[]
  allArtifacts?: Record<string, TaskArtifact[]>
}>()

const { t } = useI18n()
const loading = ref(false)
const error = ref('')
const cases = ref<TestCaseResult[]>([])
const selectedUuid = ref<string | null>(null)
const loadedPath = ref<string | null>(null)

const allArtifactsFlat = computed(() => {
  const flat: TaskArtifact[] = [...(props.artifacts || [])]
  const seen = new Set(flat.map((a) => a.path))
  for (const list of Object.values(props.allArtifacts || {})) {
    for (const a of list || []) {
      if (!seen.has(a.path)) {
        seen.add(a.path)
        flat.push(a)
      }
    }
  }
  return flat
})

const resultArtifact = computed(() => {
  const list = allArtifactsFlat.value
  return (
    list.find((a) => /intelligent-attribution.*result\.json$/i.test(a.path.replace(/\\/g, '/'))) ||
    list.find((a) => a.path.endsWith('result.json')) ||
    list.find((a) => /result\.json$/i.test(a.name)) ||
    null
  )
})

const selectedCase = computed(
  () => cases.value.find((c) => c.uuid === selectedUuid.value) || cases.value[0] || null,
)

function normalize(raw: any): TestCaseResult[] {
  const arr: any[] = Array.isArray(raw) ? raw : raw?.cases || raw?.results || raw?.data?.cases || []
  return arr.map((c: any, i: number) => ({
    exec_index: c.exec_index ?? i + 1,
    uuid: String(c.uuid || c.case_id || c.case_name || `case-${i + 1}`),
    spec: String(c.spec || ''),
    case_name: String(c.case_name || c.name || c.uuid || ''),
    category: String(c.category || ''),
    test_steps: String(c.test_steps || ''),
    report_dir: String(c.report_dir || ''),
    case_dir: c.case_dir,
    start_time: String(c.start_time || ''),
    end_time: String(c.end_time || ''),
    duration_seconds: Number(c.duration_seconds || 0),
    status: String(c.status || c.original_status || 'UNKNOWN'),
    return_code: Number(c.return_code ?? 0),
    reason: String(c.reason || c.original_reason || ''),
    ...c,
  }))
}

async function load() {
  const art = resultArtifact.value
  if (!art) {
    if (!loading.value) {
      cases.value = []
      selectedUuid.value = null
      loadedPath.value = null
    }
    return
  }
  if (loadedPath.value === art.path) return
  loading.value = true
  error.value = ''
  try {
    const res = await fetch(createArtifactUrl(props.taskId, art.path))
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const raw = await res.json()
    cases.value = normalize(raw)
    loadedPath.value = art.path
    if (!selectedUuid.value || !cases.value.some((c) => c.uuid === selectedUuid.value)) {
      selectedUuid.value = cases.value[0]?.uuid || null
    }
  } catch (e: any) {
    error.value = e?.message || 'load failed'
  } finally {
    loading.value = false
  }
}

watch(() => [resultArtifact.value?.path, props.taskId], load, { immediate: true })
watch(() => allArtifactsFlat.value.length, load)

function artifactFileUrl(path: string | null | undefined): string {
  if (!path) return '#'
  const list = allArtifactsFlat.value
  const norm = (s: string) => s.replace(/\\/g, '/')
  const target = norm(path)
  const base = target.split('/').pop() || target
  const hit =
    list.find((a) => norm(a.path) === target || norm(a.path).endsWith(target)) ||
    list.find((a) => a.name === base) ||
    list.find((a) => norm(a.path).endsWith(`/${base}`)) ||
    null
  return hit ? createArtifactUrl(props.taskId, hit.path) : '#'
}
</script>

<template>
  <div
    v-if="nodeId === 'intelligent-attribution'"
    class="attribution-panel"
    data-testid="intelligent-attribution-panel"
  >
    <div class="attribution-toolbar">
      <span class="attribution-title">{{ t('testReport.intelligentAttribution') }}</span>
      <span v-if="loading" class="attribution-hint">{{ t('common.loading') }}</span>
      <span v-else-if="error" class="attribution-hint is-error">{{ error }}</span>
      <span v-else-if="!resultArtifact" class="attribution-hint">
        {{ t('pipelineRun.artifactEmptyDefault') }}
      </span>
    </div>
    <div v-if="cases.length > 1" class="attribution-tabs">
      <button
        v-for="c in cases"
        :key="c.uuid"
        type="button"
        class="attribution-tab"
        :class="{ active: c.uuid === selectedCase?.uuid }"
        @click="selectedUuid = c.uuid"
      >
        #{{ c.exec_index }} {{ c.case_name || c.uuid }}
      </button>
    </div>
    <div v-if="selectedCase" class="attribution-body">
      <CaseAttributionDetail
        :case-result="selectedCase"
        :review-artifact-url="artifactFileUrl"
      />
    </div>
  </div>
</template>

<style scoped>
.attribution-panel {
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  background: #fff;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}
.attribution-toolbar {
  position: sticky;
  top: 0;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 14px;
  background: #f7f8fa;
  border-bottom: 1px solid var(--border-subtle, #e5e7eb);
}
.attribution-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-primary, #111827);
}
.attribution-hint {
  flex: 1;
  font-size: 11px;
  color: var(--text-muted, #9ca3af);
  font-family: monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.attribution-hint.is-error { color: #ef4444; }
.attribution-tabs {
  display: flex;
  gap: 6px;
  padding: 8px 14px 0;
  flex-wrap: wrap;
}
.attribution-tab {
  font-size: 12px;
  padding: 3px 10px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle, #e5e7eb);
  background: #fff;
  cursor: pointer;
  color: var(--text-secondary, #4b5563);
}
.attribution-tab.active {
  background: rgba(79, 110, 247, 0.1);
  border-color: rgba(79, 110, 247, 0.4);
  color: #4f6ef7;
}
.attribution-body { padding: 12px 14px 16px; }
</style>
