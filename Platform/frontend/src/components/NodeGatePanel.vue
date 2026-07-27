<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { createArtifactUrl } from '../api'
import type { TaskArtifact } from '../types'


const props = defineProps<{
  taskId: string
  artifacts: TaskArtifact[]
}>()

const { t } = useI18n()
const loading = ref(false)
const gateResults = ref<Array<{
  name: string
  passed: boolean | null
  value: unknown
}>>([])

const gateArtifacts = computed(() => props.artifacts.filter(
  artifact => artifact.path.includes('/gates/')
    && artifact.name.endsWith('.json'),
))

async function load(): Promise<void> {
  loading.value = true
  try {
    gateResults.value = await Promise.all(
      gateArtifacts.value.map(async artifact => {
        try {
          const response = await fetch(
            createArtifactUrl(props.taskId, artifact.path),
          )
          if (!response.ok) throw new Error(`HTTP ${response.status}`)
          const value = await response.json()
          return {
            name: artifact.label || artifact.name,
            passed: typeof value?.passed === 'boolean'
              ? value.passed
              : null,
            value,
          }
        } catch (error) {
          return {
            name: artifact.label || artifact.name,
            passed: false,
            value: { error: String(error) },
          }
        }
      }),
    )
  } finally {
    loading.value = false
  }
}

watch(
  () => gateArtifacts.value.map(artifact => artifact.path).join('|'),
  load,
  { immediate: true },
)
</script>

<template>
  <section class="gate-panel" data-testid="node-gate-panel">
    <p v-if="loading" class="empty">{{ t('pipelineRun.loadingHint') }}</p>
    <p v-else-if="!gateResults.length" class="empty">
      {{ t('pipelineRun.gateEmpty') }}
    </p>
    <template v-else>
      <article
        v-for="gate in gateResults"
        :key="gate.name"
        class="gate-card"
        :class="{
          passed: gate.passed === true,
          failed: gate.passed === false,
        }"
      >
        <header>
          <strong>{{ gate.name }}</strong>
          <span>{{ gate.passed === true
            ? t('pipelineRun.gatePassed')
            : gate.passed === false
              ? t('pipelineRun.gateFailed')
              : t('pipelineRun.gateUnknown') }}</span>
        </header>
        <pre>{{ JSON.stringify(gate.value, null, 2) }}</pre>
      </article>
    </template>
  </section>
</template>

<style scoped>
.gate-panel { height:100%; overflow:auto; padding:16px; background:#f7f8fa; }
.gate-card { margin-bottom:12px; overflow:hidden; border:1px solid var(--border-subtle); border-left:4px solid #94a3b8; border-radius:8px; background:#fff; }
.gate-card.passed { border-left-color:#22c55e; }
.gate-card.failed { border-left-color:#ef4444; }
.gate-card header { display:flex; justify-content:space-between; gap:12px; padding:10px 12px; border-bottom:1px solid var(--border-subtle); font-size:12px; }
.gate-card pre { overflow:auto; margin:0; padding:12px; color:var(--text-secondary); font-size:11px; }
.empty { display:flex; height:100%; align-items:center; justify-content:center; color:var(--text-muted); font-size:12px; }
</style>
