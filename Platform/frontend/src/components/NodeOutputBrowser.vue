<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/core'
import jsonLanguage from 'highlight.js/lib/languages/json'
import bashLanguage from 'highlight.js/lib/languages/bash'
import javascriptLanguage from 'highlight.js/lib/languages/javascript'
import typescriptLanguage from 'highlight.js/lib/languages/typescript'
import pythonLanguage from 'highlight.js/lib/languages/python'
import yamlLanguage from 'highlight.js/lib/languages/yaml'
import xmlLanguage from 'highlight.js/lib/languages/xml'
import cssLanguage from 'highlight.js/lib/languages/css'
import markdownLanguage from 'highlight.js/lib/languages/markdown'
import 'highlight.js/styles/github.css'

import {
  createArtifactRawUrl,
  createArtifactUrl,
} from '../api'
import {
  artifactAncestorDirectories,
  buildArtifactTree,
  flattenArtifactTree,
} from '../features/tasks/artifactTree'
import type { TaskArtifact } from '../types'


const props = withDefaults(defineProps<{
  taskId: string
  nodeId: string | null
  artifacts: TaskArtifact[]
  loading: boolean
  title: string
  emptyText: string
  selectedPath: string | null
  showList?: boolean
}>(), {
  showList: true,
})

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
const expandedDirectories = ref(new Set<string>())
const imageDimensions = ref<{ w: number; h: number } | null>(null)

hljs.registerLanguage('json', jsonLanguage)
hljs.registerLanguage('bash', bashLanguage)
hljs.registerLanguage('javascript', javascriptLanguage)
hljs.registerLanguage('typescript', typescriptLanguage)
hljs.registerLanguage('python', pythonLanguage)
hljs.registerLanguage('yaml', yamlLanguage)
hljs.registerLanguage('xml', xmlLanguage)
hljs.registerLanguage('css', cssLanguage)
hljs.registerLanguage('markdown', markdownLanguage)

const markdown = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: false,
  highlight(str: string, lang: string): string {
    if (lang && hljs.getLanguage(lang)) {
      try {
        return `<pre class="hljs"><code>${
          hljs.highlight(str, { language: lang, ignoreIllegals: true }).value
        }</code></pre>`
      } catch {
        // fall through to default
      }
    }
    return `<pre class="hljs"><code>${markdown.utils.escapeHtml(str)}</code></pre>`
  },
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

const groupedArtifacts = computed(() => (
  (['android', 'harmony', 'ios', 'common'] as const)
    .map(platform => {
      const artifacts = props.artifacts.filter(
        artifact => artifact.platform === platform,
      )
      const tree = buildArtifactTree(artifacts, props.nodeId)
      const expansionPrefix = `${platform}:`
      const platformExpandedDirectories = new Set(
        [...expandedDirectories.value]
          .filter(path => path.startsWith(expansionPrefix))
          .map(path => path.slice(expansionPrefix.length)),
      )
      return {
        key: `${props.nodeId ?? 'none'}:${platform}`,
        platform,
        label: platformLabels[platform],
        artifacts,
        visible: flattenArtifactTree(tree, platformExpandedDirectories),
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

function directoryExpansionKey(
  platform: TaskArtifact['platform'],
  path: string,
): string {
  return `${platform}:${path}`
}

function isDirectoryExpanded(
  platform: TaskArtifact['platform'],
  path: string,
): boolean {
  return expandedDirectories.value.has(directoryExpansionKey(platform, path))
}

function toggleDirectory(
  platform: TaskArtifact['platform'],
  path: string,
): void {
  const next = new Set(expandedDirectories.value)
  const key = directoryExpansionKey(platform, path)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedDirectories.value = next
}

function expandSelectedAncestors(path: string | null): void {
  if (!path) return
  const artifact = props.artifacts.find(candidate => candidate.path === path)
  if (!artifact) return
  const next = new Set(expandedDirectories.value)
  for (const directory of artifactAncestorDirectories(path, props.nodeId)) {
    next.add(directoryExpansionKey(artifact.platform, directory))
  }
  expandedDirectories.value = next
}

function selectArtifact(artifact: TaskArtifact): void {
  emit('update:selectedPath', artifact.path)
}

async function loadPreview(artifact: TaskArtifact): Promise<void> {
  previewLoading.value = true
  previewError.value = ''
  previewContent.value = ''
  previewHtml.value = ''
  imageDimensions.value = null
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
    if (selected) {
      expandSelectedAncestors(selected.path)
      loadPreview(selected)
    }
    else {
      expandSelectedAncestors(props.artifacts[0].path)
      selectArtifact(props.artifacts[0])
    }
  },
  { immediate: true },
)

watch(
  () => props.selectedPath,
  async (path) => {
    expandSelectedAncestors(path)
    if (!path) return
    const artifact = props.artifacts.find(
      candidate => candidate.path === path,
    )
    if (artifact) await loadPreview(artifact)
  },
)

function onImageLoad(e: Event): void {
  const img = e.target as HTMLImageElement
  if (img.naturalWidth > 0) {
    imageDimensions.value = { w: img.naturalWidth, h: img.naturalHeight }
  }
}
</script>

<template>
  <div
    class="node-output-browser"
    :class="{ 'single-column': !showList }"
    data-testid="node-output-browser"
  >
    <aside v-if="showList" class="output-list">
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
          <template v-for="row in group.visible" :key="row.node.key">
            <button
              v-if="row.node.kind === 'directory'"
              type="button"
              class="tree-row directory-row"
              :class="{ expanded: isDirectoryExpanded(group.platform, row.node.path) }"
              :style="{ paddingLeft: `${10 + row.depth * 16}px` }"
              :data-tree-path="row.node.path"
              :aria-expanded="isDirectoryExpanded(group.platform, row.node.path)"
              @click="toggleDirectory(group.platform, row.node.path)"
            >
              <span class="tree-chevron" aria-hidden="true">›</span>
              <span class="folder-icon" aria-hidden="true" />
              <span class="tree-main">
                <strong>{{ row.node.name }}</strong>
              </span>
              <span class="tree-count">{{ row.node.fileCount }}</span>
            </button>
            <button
              v-else
              type="button"
              class="tree-row output-row"
              :class="{ active: selectedPath === row.node.artifact.path }"
              :style="{ paddingLeft: `${30 + row.depth * 16}px` }"
              :data-artifact-path="row.node.artifact.path"
              @click="selectArtifact(row.node.artifact)"
            >
              <span class="kind">{{ typeLabel(row.node.artifact) }}</span>
              <span class="tree-main">
                <strong>{{ row.node.name }}</strong>
                <small>{{ row.node.artifact.label }}</small>
              </span>
              <span class="tree-size">{{ sizeLabel(row.node.artifact.size) }}</span>
            </button>
          </template>
        </section>
      </div>
      <p v-else class="empty">{{ emptyText }}</p>
    </aside>

    <section class="output-preview">
      <header v-if="selectedArtifact" class="preview-header">
        <div>
          <strong>{{ selectedArtifact.name }}</strong>
          <small>
            {{ typeLabel(selectedArtifact) }} · {{ sizeLabel(selectedArtifact.size) }}
            <template v-if="imageDimensions"> · {{ imageDimensions.w }}×{{ imageDimensions.h }}</template>
          </small>
        </div>
        <nav>
          <a
            v-if="showList && !selectedArtifact.is_directory"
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
        <img :src="previewUrl" :alt="selectedArtifact.name" @load="onImageLoad" />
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
.output-header div,.preview-header div,.tree-main { min-width:0; display:flex; flex-direction:column; gap:2px; }
.output-header small,.preview-header small,.tree-main small { color:var(--text-muted); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.output-header button,.preview-header a { color:var(--accent-blue); font-size:12px; }
.output-groups h4 { display:flex; justify-content:space-between; padding:8px 12px; background:#f7f8fa; color:var(--text-secondary); font-size:11px; }
.tree-row { display:grid; width:100%; min-height:40px; align-items:center; gap:8px; padding-top:7px; padding-right:12px; padding-bottom:7px; border-bottom:1px solid var(--border-subtle); text-align:left; font-size:11px; }
.tree-row:hover,.tree-row.active { background:#eef5ff; }
.directory-row { grid-template-columns:12px 16px minmax(0,1fr) auto; color:var(--text-secondary); }
.directory-row strong { color:var(--text-primary); font-weight:600; }
.tree-chevron { display:inline-block; color:var(--text-muted); font-size:18px; line-height:1; transform-origin:center; transition:transform .15s ease; }
.directory-row.expanded .tree-chevron { transform:rotate(90deg); }
.folder-icon { position:relative; width:15px; height:11px; border-radius:2px; background:#8eb8f3; }
.folder-icon::before { position:absolute; top:-3px; left:1px; width:7px; height:4px; border-radius:2px 2px 0 0; background:#8eb8f3; content:''; }
.output-row { grid-template-columns:44px minmax(0,1fr) auto; }
.kind { color:var(--accent-blue); font-family:monospace; font-size:10px; }
.tree-count,.tree-size { color:var(--text-muted); font-variant-numeric:tabular-nums; }
.output-preview { min-width:0; overflow:auto; display:flex; flex-direction:column; }
.preview-header nav { display:flex; gap:10px; flex-shrink:0; }
.output-preview iframe,.image-stage,.output-preview pre,.markdown-preview { flex:1; min-height:0; border:0; margin:0; padding:18px; overflow:auto; }
.output-preview pre { background:#161622; color:#e5e7eb; white-space:pre-wrap; }
.image-stage { display:flex; align-items:center; justify-content:center; background:#eef1f5; }
.image-stage img { max-width:100%; max-height:100%; object-fit:contain; }
.empty { margin:auto; padding:24px; color:var(--text-muted); text-align:center; }
.error { color:var(--accent-red); }
.markdown-preview :deep(pre) { overflow:auto; background:#f5f7fa; padding:12px; margin:0.6em 0; border-radius:6px; font-size:0.85em; line-height:1.5; }
.markdown-preview :deep(.hljs) { background:#f5f7fa; }
/* --- Markdown element styles --- */
.markdown-preview :deep(h1) { font-size:1.5em; font-weight:700; margin:0.8em 0 0.5em; padding-bottom:0.3em; border-bottom:2px solid #e5e7eb; }
.markdown-preview :deep(h2) { font-size:1.25em; font-weight:700; margin:0.7em 0 0.4em; padding-bottom:0.25em; border-bottom:1px solid #e5e7eb; }
.markdown-preview :deep(h3) { font-size:1.1em; font-weight:600; margin:0.6em 0 0.35em; }
.markdown-preview :deep(h4) { font-size:1em; font-weight:600; margin:0.5em 0 0.3em; }
.markdown-preview :deep(h5) { font-size:0.9em; font-weight:600; margin:0.5em 0 0.3em; }
.markdown-preview :deep(h6) { font-size:0.85em; font-weight:600; color:#6b7280; margin:0.5em 0 0.3em; }
.markdown-preview :deep(p) { margin:0.5em 0; line-height:1.7; }
.markdown-preview :deep(ul), .markdown-preview :deep(ol) { margin:0.4em 0; padding-left:1.8em; }
.markdown-preview :deep(li) { margin:0.2em 0; line-height:1.6; }
.markdown-preview :deep(li > ul), .markdown-preview :deep(li > ol) { margin:0.2em 0; }
.markdown-preview :deep(blockquote) { margin:0.6em 0; padding:0.4em 1em; border-left:4px solid #d1d5db; color:#6b7280; background:#fafafa; }
.markdown-preview :deep(blockquote p) { margin:0.3em 0; }
.markdown-preview :deep(table) { border-collapse:collapse; width:100%; margin:0.6em 0; font-size:0.9em; }
.markdown-preview :deep(th), .markdown-preview :deep(td) { border:1px solid #e5e7eb; padding:6px 12px; text-align:left; }
.markdown-preview :deep(th) { background:#f9fafb; font-weight:600; }
.markdown-preview :deep(tr:nth-child(even)) { background:#fafbfc; }
.markdown-preview :deep(code) { background:#f3f4f6; color:#dc2626; padding:1px 5px; border-radius:3px; font-size:0.88em; font-family:'SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace; }
.markdown-preview :deep(pre code) { background:transparent; color:inherit; padding:0; border-radius:0; font-size:1em; }
.markdown-preview :deep(a) { color:#2563eb; text-decoration:none; }
.markdown-preview :deep(a:hover) { text-decoration:underline; }
.markdown-preview :deep(hr) { border:0; border-top:1px solid #e5e7eb; margin:1em 0; }
.markdown-preview :deep(img) { max-width:100%; border-radius:4px; }
.markdown-preview :deep(strong) { font-weight:700; }
.markdown-preview :deep(em) { font-style:italic; }
@media (max-width: 900px) { .node-output-browser { grid-template-columns:1fr; grid-template-rows:minmax(180px,35%) minmax(0,1fr); } .output-list { border-right:0; border-bottom:1px solid var(--border-subtle); } }
.node-output-browser.single-column { grid-template-columns:minmax(0, 1fr); grid-template-rows:minmax(0, 1fr); }
</style>
