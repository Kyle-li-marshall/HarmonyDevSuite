<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/core'
import jsonLanguage from 'highlight.js/lib/languages/json'
import bashLanguage from 'highlight.js/lib/languages/bash'
import yamlLanguage from 'highlight.js/lib/languages/yaml'
import xmlLanguage from 'highlight.js/lib/languages/xml'
import powershellLanguage from 'highlight.js/lib/languages/powershell'
import markdownLanguage from 'highlight.js/lib/languages/markdown'
import 'highlight.js/styles/github.css'

// Markdown rendering follows NodeOutputBrowser.vue's proven config
// (html:false + linkify + custom highlight). Powershell added because the
// Cangjie setup guide uses powershell code fences; jsonc is not a registered
// hljs language so it falls back to json via the langAlias map.
hljs.registerLanguage('json', jsonLanguage)
hljs.registerLanguage('bash', bashLanguage)
hljs.registerLanguage('yaml', yamlLanguage)
hljs.registerLanguage('xml', xmlLanguage)
hljs.registerLanguage('powershell', powershellLanguage)
hljs.registerLanguage('markdown', markdownLanguage)

const langAlias: Record<string, string> = {
  jsonc: 'json',
  sh: 'bash',
  shell: 'bash',
  powershell: 'powershell',
  ps1: 'powershell',
}

const markdown = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: false,
  highlight(str: string, lang: string): string {
    const resolved = langAlias[lang.toLowerCase()] || lang.toLowerCase()
    if (resolved && hljs.getLanguage(resolved)) {
      try {
        return `<pre class="hljs"><code>${
          hljs.highlight(str, { language: resolved, ignoreIllegals: true }).value
        }</code></pre>`
      } catch {
        // fall through to default
      }
    }
    return `<pre class="hljs"><code>${markdown.utils.escapeHtml(str)}</code></pre>`
  },
})

// Post-process rendered HTML: open all links in a new tab so the guide drawer
// stays open while the user follows an external link. markdown-it linkify
// generates bare <a href> without target by default.
function withBlankTargets(html: string): string {
  return html.replace(/<a\s+href=/gi, '<a target="_blank" rel="noopener" href=')
}

const props = defineProps<{
  visible: boolean
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
}>()

const { t } = useI18n()
const guideHtml = ref('')
const guideError = ref('')
const guideLoading = ref(false)
const fullscreen = ref(false)
let loaded = false

async function loadGuide() {
  if (loaded) return
  guideLoading.value = true
  guideError.value = ''
  try {
    const res = await fetch('/guides/cangjie-setup.md')
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`)
    }
    const text = await res.text()
    guideHtml.value = withBlankTargets(markdown.render(text))
    loaded = true
  } catch (e: any) {
    guideError.value = e?.message || String(e)
  } finally {
    guideLoading.value = false
  }
}

// Lazy-load on first open; reset fullscreen on close
watch(
  () => props.visible,
  (open) => {
    if (open) {
      loadGuide()
    } else {
      fullscreen.value = false
    }
  },
)

function close() {
  emit('update:visible', false)
}
</script>

<template>
  <el-drawer
    :model-value="visible"
    :title="t('envConfig.cangjieSetupGuide')"
    direction="rtl"
    :size="fullscreen ? '100%' : '800px'"
    :close-on-click-modal="true"
    class="cangjie-guide-drawer"
    @update:model-value="close"
  >
    <template #header>
      <div class="flex items-center justify-between w-full pr-2">
        <span class="text-[16px] font-medium text-[var(--text-primary)] truncate">{{ t('envConfig.cangjieSetupGuide') }}</span>
        <el-button text size="small" @click="fullscreen = !fullscreen" class="!p-1 !h-7">
          <svg
            v-if="!fullscreen"
            viewBox="0 0 16 16"
            class="w-4 h-4"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
          >
            <path d="M2 2h5M2 2v5M14 2H9M14 2v5M2 14h5M2 14v-5M14 14H9M14 14v-5" />
          </svg>
          <svg
            v-else
            viewBox="0 0 16 16"
            class="w-4 h-4"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
          >
            <path d="M7 2H2v5M9 14h5V9" />
          </svg>
        </el-button>
      </div>
    </template>

    <div v-if="guideLoading" class="p-6 text-[var(--text-muted)] text-[13px]">
      {{ t('envConfig.loading') || 'Loading…' }}
    </div>
    <div v-else-if="guideError" class="p-6 text-[var(--accent-red)] text-[13px]">
      {{ t('envConfig.cangjieGuideLoadFailed') }}: {{ guideError }}
    </div>
    <!-- eslint-disable-next-line vue/no-v-html -- guide is a static repo asset, html:false sanitizes inline html -->
    <div v-else class="markdown-preview cangjie-guide-content" v-html="guideHtml"></div>
  </el-drawer>
</template>

<style scoped>
.markdown-preview { padding: 20px 24px; overflow: auto; height: 100%; font-size: 14px; color: var(--text-primary); line-height: 1.6; }
.markdown-preview :deep(pre) { overflow: auto; background: #f5f7fa; padding: 12px; margin: 0.6em 0; border-radius: 6px; font-size: 0.85em; line-height: 1.5; }
.markdown-preview :deep(.hljs) { background: #f5f7fa; }
/* --- Markdown element styles (mirrors NodeOutputBrowser.vue) --- */
.markdown-preview :deep(h1) { font-size: 1.5em; font-weight: 700; margin: 0.8em 0 0.5em; padding-bottom: 0.3em; border-bottom: 2px solid #e5e7eb; }
.markdown-preview :deep(h2) { font-size: 1.25em; font-weight: 700; margin: 0.7em 0 0.4em; padding-bottom: 0.25em; border-bottom: 1px solid #e5e7eb; }
.markdown-preview :deep(h3) { font-size: 1.1em; font-weight: 600; margin: 0.6em 0 0.35em; }
.markdown-preview :deep(h4) { font-size: 1em; font-weight: 600; margin: 0.5em 0 0.3em; }
.markdown-preview :deep(h5) { font-size: 0.9em; font-weight: 600; margin: 0.5em 0 0.3em; }
.markdown-preview :deep(h6) { font-size: 0.85em; font-weight: 600; color: #6b7280; margin: 0.5em 0 0.3em; }
.markdown-preview :deep(p) { margin: 0.5em 0; line-height: 1.7; }
.markdown-preview :deep(ul), .markdown-preview :deep(ol) { margin: 0.4em 0; padding-left: 1.8em; }
.markdown-preview :deep(li) { margin: 0.2em 0; line-height: 1.6; }
.markdown-preview :deep(li > ul), .markdown-preview :deep(li > ol) { margin: 0.2em 0; }
.markdown-preview :deep(blockquote) { margin: 0.6em 0; padding: 0.4em 1em; border-left: 4px solid #d1d5db; color: #6b7280; background: #fafafa; }
.markdown-preview :deep(blockquote p) { margin: 0.3em 0; }
.markdown-preview :deep(table) { border-collapse: collapse; width: 100%; margin: 0.6em 0; font-size: 0.9em; }
.markdown-preview :deep(th), .markdown-preview :deep(td) { border: 1px solid #e5e7eb; padding: 6px 12px; text-align: left; }
.markdown-preview :deep(th) { background: #f9fafb; font-weight: 600; }
.markdown-preview :deep(tr:nth-child(even)) { background: #fafbfc; }
.markdown-preview :deep(code) { background: #f3f4f6; color: #dc2626; padding: 1px 5px; border-radius: 3px; font-size: 0.88em; font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace; }
.markdown-preview :deep(pre code) { background: transparent; color: inherit; padding: 0; border-radius: 0; font-size: 1em; }
.markdown-preview :deep(a) { color: #2563eb; text-decoration: none; }
.markdown-preview :deep(a:hover) { text-decoration: underline; }
.markdown-preview :deep(hr) { border: 0; border-top: 1px solid #e5e7eb; margin: 1em 0; }
.markdown-preview :deep(img) { max-width: 100%; border-radius: 4px; }
.markdown-preview :deep(strong) { font-weight: 700; }
.markdown-preview :deep(em) { font-style: italic; }
</style>
