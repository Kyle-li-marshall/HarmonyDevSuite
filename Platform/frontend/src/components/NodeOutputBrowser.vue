<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/core'
import jsonLanguage from 'highlight.js/lib/languages/json'

import {
  createArtifactRawUrl,
  createArtifactUrl,
} from '../api'
import type { TaskArtifact } from '../types'


const props = defineProps<{
  taskId: string
  nodeId: string | null
  artifacts: TaskArtifact[]
  loading: boolean
  title: string
  emptyText: string
  selectedPath: string | null
}>()

const emit = defineEmits<{
  refresh: []
  'update:selectedPath': [value: string | null]
}>()

const { t } = useI18n()
const previewLoading = ref(false)
const previewError = ref('')
const previewKind = ref<'markdown' | 'json' | 'text' | 'frame' | 'image'>('text')
const previewContent = ref('')
const previewHtml = ref('')
const previewUrl = ref('')
const expandedGroups = ref(new Set<string>())

hljs.registerLanguage('json', jsonLanguage)
const markdown = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
})

const selectedArtifact = computed(() => (
  props.selectedPath
    ? props.artifacts.find(artifact => artifact.path === props.selectedPath)
      ?? null
    : null
))

const platformLabels: Record<TaskArtifact['platform'], string> = {
  android: 'Android',
  harmony: 'HarmonyOS',
  ios: 'iOS',
  common: 'Common',
}

function priority(artifact: TaskArtifact): number {
  const text = `${artifact.name} ${artifact.path} ${artifact.label}`.toLowerCase()
  if (['apk', 'aab', 'hap', 'har', 'ipa', 'framework'].includes(artifact.type)) return 0
  if (/final-report|validation-report|migration-report/.test(text)) return 1
  if (/scope|feature_tree/.test(text)) return 2
  return artifact.is_current ? 3 : 4
}

const groupedArtifacts = computed(() => (
  (['android', 'harmony', 'ios', 'common'] as const)
    .map(platform => {
      const artifacts = [...props.artifacts]
        .filter(artifact => artifact.platform === platform)
        .sort(
          (left, right) => priority(left) - priority(right)
            || right.modified_at - left.modified_at,
        )
      const key = `${props.nodeId ?? 'none'}:${platform}`
      const expanded = expandedGroups.value.has(key)
      return {
        key,
        platform,
        label: platformLabels[platform],
        artifacts,
        visible: expanded ? artifacts : artifacts.slice(0, 8),
        hidden: Math.max(0, artifacts.length - 8),
        expanded,
      }
    })
    .filter(group => group.artifacts.length)
))

function artifactUrl(path: string): string {
  return createArtifactUrl(props.taskId, path)
}

function artifactRawUrl(path: string): string {
  return createArtifactRawUrl(props.taskId, path)
}

function openUrl(artifact: TaskArtifact): string {
  return /\.html?$/i.test(artifact.name)
    ? artifactRawUrl(artifact.path)
    : artifactUrl(artifact.path)
}

function isPreviewable(artifact: TaskArtifact): boolean {
  if (artifact.is_directory) return false
  return artifact.type === 'image'
    || artifact.is_text
    || ['data', 'report'].includes(artifact.type)
    || /\.(pdf|html?|png|jpe?g|webp)$/i.test(artifact.name)
}

function typeLabel(artifact: TaskArtifact): string {
  return artifact.type.toUpperCase()
}

function sizeLabel(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

function toggleGroup(key: string): void {
  const next = new Set(expandedGroups.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedGroups.value = next
}

async function selectArtifact(artifact: TaskArtifact): Promise<void> {
  emit('update:selectedPath', artifact.path)
  await loadPreview(artifact)
}

async function loadPreview(artifact: TaskArtifact): Promise<void> {
  previewLoading.value = true
  previewError.value = ''
  previewContent.value = ''
  previewHtml.value = ''
  const lowerName = artifact.name.toLowerCase()
  previewUrl.value = /\.html?$/.test(lowerName)
    ? artifactRawUrl(artifact.path)
    : artifactUrl(artifact.path)

  if (!isPreviewable(artifact)) {
    previewKind.value = 'text'
    previewLoading.value = false
    return
  }
  if (artifact.type === 'image' || /\.(png|jpe?g|webp)$/.test(lowerName)) {
    previewKind.value = 'image'
    previewLoading.value = false
    return
  }
  if (/\.(pdf|html?)$/.test(lowerName)) {
    previewKind.value = 'frame'
    previewLoading.value = false
    return
  }

  try {
    const response = await fetch(previewUrl.value)
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    const raw = await response.text()
    const text = raw.length > 512 * 1024
      ? `${raw.slice(0, 512 * 1024)}\n[... truncated ...]`
      : raw
    if (/\.md|\.markdown$/.test(lowerName)) {
      previewKind.value = 'markdown'
      previewHtml.value = markdown.render(text)
    } else if (/\.json5?$/.test(lowerName)) {
      previewKind.value = 'json'
      let formatted = text
      try {
        formatted = JSON.stringify(JSON.parse(text), null, 2)
      } catch {
        // Invalid JSON remains visible; its quick gate communicates failure.
      }
      previewContent.value = formatted
      previewHtml.value = hljs.highlight(formatted, {
        language: 'json',
      }).value
    } else {
      previewKind.value = 'text'
      previewContent.value = text
    }
  } catch (reason: any) {
    previewError.value = reason?.message || t('pipelineRun.previewFailed')
  } finally {
    previewLoading.value = false
  }
}

watch(
  () => props.artifacts.map(artifact => artifact.path).join('|'),
  () => {
    if (!props.artifacts.length) {
      emit('update:selectedPath', null)
      return
    }
    const selected = selectedArtifact.value
    if (selected) loadPreview(selected)
    else selectArtifact(props.artifacts[0])
  },
  { immediate: true },
)
</script>

<template>
  <div class="node-output-browser" data-testid="node-output-browser">
    <aside class="output-list">
      <header class="output-header">
        <div>
          <strong>{{ title }}</strong>
          <small v-if="nodeId">{{ nodeId }}</small>
        </div>
        <button type="button" :disabled="loading" @click="emit('refresh')">
          {{ t('pipelineRun.refresh') }}
        </button>
      </header>
      <div v-if="groupedArtifacts.length" class="output-groups">
        <section v-for="group in groupedArtifacts" :key="group.key">
          <h4>{{ group.label }} <span>{{ group.artifacts.length }}</span></h4>
          <button
            v-for="artifact in group.visible"
            :key="artifact.path"
            type="button"
            class="output-row"
            :class="{ active: selectedPath === artifact.path }"
            @click="selectArtifact(artifact)"
          >
            <span class="kind">{{ typeLabel(artifact) }}</span>
            <span class="output-main">
              <strong>{{ artifact.name }}</strong>
              <small>{{ artifact.label }} · {{ artifact.path }}</small>
            </span>
            <span>{{ artifact.is_directory ? t('pipelineRun.artifactDirLabel') : sizeLabel(artifact.size) }}</span>
          </button>
          <button
            v-if="group.hidden"
            type="button"
            class="show-more"
            @click="toggleGroup(group.key)"
          >
            {{ group.expanded
              ? t('pipelineRun.artifactCollapse')
              : t('pipelineRun.artifactShowMore', { count: group.hidden }) }}
          </button>
        </section>
      </div>
      <p v-else class="empty">{{ emptyText }}</p>
    </aside>

    <section class="output-preview">
      <header v-if="selectedArtifact" class="preview-header">
        <div>
          <strong>{{ selectedArtifact.name }}</strong>
          <small>{{ typeLabel(selectedArtifact) }} · {{ sizeLabel(selectedArtifact.size) }}</small>
        </div>
        <nav>
          <a
            v-if="!selectedArtifact.is_directory"
            :href="artifactUrl(selectedArtifact.path)"
            :download="selectedArtifact.name"
          >{{ t('pipelineRun.artifactDownload') }}</a>
          <a :href="openUrl(selectedArtifact)" target="_blank">
            {{ t('pipelineRun.artifactOpenNew') }}
          </a>
        </nav>
      </header>
      <p v-if="!selectedArtifact" class="empty">{{ t('pipelineRun.artifactSelectFileHint') }}</p>
      <p v-else-if="previewLoading" class="empty">{{ t('pipelineRun.loadingHint') }}</p>
      <p v-else-if="previewError" class="empty error">{{ previewError }}</p>
      <iframe
        v-else-if="isPreviewable(selectedArtifact) && previewKind === 'frame'"
        :src="previewUrl"
      />
      <div
        v-else-if="isPreviewable(selectedArtifact) && previewKind === 'image'"
        class="image-stage"
      >
        <img :src="previewUrl" :alt="selectedArtifact.name" />
      </div>
      <article
        v-else-if="isPreviewable(selectedArtifact) && previewKind === 'markdown'"
        class="markdown-preview"
        v-html="previewHtml"
      />
      <pre
        v-else-if="isPreviewable(selectedArtifact) && previewKind === 'json'"
      ><code v-html="previewHtml" /></pre>
      <pre v-else-if="isPreviewable(selectedArtifact)">{{ previewContent }}</pre>
      <div v-else class="empty">
        <strong>{{ t('pipelineRun.artifactBinaryTitle') }}</strong>
        <p>{{ t('pipelineRun.artifactBinaryDesc') }}</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.node-output-browser { display:grid; grid-template-columns:minmax(280px, 36%) minmax(0, 1fr); min-height:0; height:100%; background:#fff; }
.output-list { min-width:0; overflow:auto; border-right:1px solid var(--border-subtle); }
.output-header,.preview-header { position:sticky; top:0; z-index:2; display:flex; align-items:center; justify-content:space-between; gap:12px; min-height:58px; padding:10px 14px; border-bottom:1px solid var(--border-subtle); background:#fff; }
.output-header div,.preview-header div,.output-main { min-width:0; display:flex; flex-direction:column; gap:3px; }
.output-header small,.preview-header small,.output-main small { color:var(--text-muted); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.output-header button,.preview-header a,.show-more { color:var(--accent-blue); font-size:12px; }
.output-groups h4 { display:flex; justify-content:space-between; padding:8px 12px; background:#f7f8fa; color:var(--text-secondary); font-size:11px; }
.output-row { display:grid; width:100%; grid-template-columns:52px minmax(0,1fr) auto; align-items:center; gap:8px; padding:9px 12px; border-bottom:1px solid var(--border-subtle); text-align:left; font-size:11px; }
.output-row:hover,.output-row.active { background:#eef5ff; }
.kind { color:var(--accent-blue); font-family:monospace; }
.show-more { width:100%; padding:8px; }
.output-preview { min-width:0; overflow:auto; display:flex; flex-direction:column; }
.preview-header nav { display:flex; gap:10px; flex-shrink:0; }
.output-preview iframe,.image-stage,.output-preview pre,.markdown-preview { flex:1; min-height:0; border:0; margin:0; padding:18px; overflow:auto; }
.output-preview pre { background:#161622; color:#e5e7eb; white-space:pre-wrap; }
.image-stage { display:flex; align-items:center; justify-content:center; background:#eef1f5; }
.image-stage img { max-width:100%; max-height:100%; object-fit:contain; }
.empty { margin:auto; padding:24px; color:var(--text-muted); text-align:center; }
.error { color:var(--accent-red); }
.markdown-preview :deep(pre) { overflow:auto; background:#f5f7fa; padding:12px; }
@media (max-width: 900px) { .node-output-browser { grid-template-columns:1fr; grid-template-rows:minmax(180px,35%) minmax(0,1fr); } .output-list { border-right:0; border-bottom:1px solid var(--border-subtle); } }
</style>
