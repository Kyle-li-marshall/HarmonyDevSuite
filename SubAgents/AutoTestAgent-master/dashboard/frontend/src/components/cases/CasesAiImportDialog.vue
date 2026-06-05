<template>
  <UiModal v-model="visible" :title="step === 'input' ? 'AI 智能导入' : `AI 解析结果 (${parsedCases.length} 个用例)`" :width="step === 'input' ? 560 : 720" @close="handleClose" class="ai-import-dialog">
    <div v-if="step === 'input'" class="ai-input-step">
      <p class="ai-input-desc">粘贴或输入任意内容（需求文档、测试描述、步骤列表等），AI 将自动解析为结构化测试用例。</p>
      <div class="ui-form-item">
        <label class="ui-form-label">领域</label>
        <UiSelect v-model="defaultDomain" :options="domainOptions" placeholder="选择领域" />
      </div>
      <div class="ui-form-item">
        <UiInput v-model="content" type="textarea" :rows="10" placeholder="在此粘贴或输入内容，例如：&#10;&#10;1. 打开抖音应用，验证首页视频自动播放功能&#10;2. 进入华为商城，搜索手机并添加到购物车&#10;3. 测试知乎搜索功能，输入关键词后验证结果列表展示正确&#10;..." />
      </div>
      <div v-if="error" class="ai-import-error">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><circle cx="7" cy="7" r="6" stroke="currentColor" stroke-width="1.2"/><path d="M7 4v3M7 9h.01" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>
        {{ error }}
      </div>
    </div>

    <div v-else class="ai-results-step">
      <p class="ai-results-desc">AI 已解析出 {{ parsedCases.length }} 个用例，请检查并调整后导入。</p>
      <div class="ai-cases-list">
        <div v-for="(c, idx) in parsedCases" :key="idx" class="ai-case-item" :class="{ collapsed: caseCollapsed[idx] }">
          <div class="ai-case-header" @click="toggleCollapse(idx)">
            <span class="ai-case-index">{{ idx + 1 }}</span>
            <span class="ai-case-title">{{ c.original_content || c.app_name || '未命名用例' }}</span>
            <span class="domain-badge ai-case-domain" :style="{ background: getDomainColor(c.domain) + '14', color: getDomainColor(c.domain), borderColor: getDomainColor(c.domain) + '30' }">{{ c.domain }}</span>
            <button class="ai-case-remove" @click.stop="removeCase(idx)" title="移除此用例">
              <svg width="12" height="12" viewBox="0 0 14 14" fill="none"><path d="M3 3l8 8M11 3l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
            </button>
            <svg class="ai-case-chevron" width="12" height="12" viewBox="0 0 12 12" fill="none" :class="{ rotated: !caseCollapsed[idx] }"><path d="M3 4.5l3 3 3-3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </div>
          <div v-show="!caseCollapsed[idx]" class="ai-case-body">
            <div class="ai-case-columns">
              <div class="ai-case-col">
                <label class="ai-field-label">领域</label>
                <UiSelect v-model="c.domain" :options="domainOptions" placeholder="选择领域" />
              </div>
              <div class="ai-case-col">
                <label class="ai-field-label">应用名称</label>
                <UiInput v-model="c.app_name" placeholder="应用名称" />
              </div>
              <div class="ai-case-col">
                <label class="ai-field-label">应用包名</label>
                <UiInput v-model="c.bundle_name" placeholder="应用包名" />
              </div>
            </div>
            <div class="ai-case-field">
              <label class="ai-field-label">原始内容</label>
              <UiInput v-model="c.original_content" type="textarea" :rows="2" placeholder="用例描述" />
            </div>
            <div class="ai-case-field">
              <label class="ai-field-label">测试步骤</label>
              <UiInput v-model="c.test_steps" type="textarea" :rows="3" placeholder="测试步骤" />
            </div>
          </div>
        </div>
      </div>
      <div v-if="parsedCases.length === 0" class="ai-no-cases">
        <p>没有可导入的用例</p>
      </div>
    </div>

    <template #footer>
      <template v-if="step === 'input'">
        <UiButton @click="visible = false">取消</UiButton>
        <UiButton type="primary" @click="handleParse" :loading="parsing" :disabled="!content.trim()">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" style="margin-right:4px"><path d="M12 2a4 4 0 014 4v1h1a3 3 0 013 3v1a3 3 0 01-3 3h-1v4a4 4 0 01-8 0v-4H7a3 3 0 01-3-3v-1a3 3 0 013-3h1V6a4 4 0 014-4z" stroke="currentColor" stroke-width="1.5"/></svg>
          {{ parsing ? 'AI 分析中...' : 'AI 分析' }}
        </UiButton>
      </template>
      <template v-else>
        <UiButton @click="step = 'input'">返回修改</UiButton>
        <UiButton type="primary" @click="handleImport" :loading="importing" :disabled="parsedCases.length === 0">
          {{ importing ? '导入中...' : `导入 ${parsedCases.length} 个用例` }}
        </UiButton>
      </template>
    </template>
  </UiModal>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { UiButton, UiInput, UiSelect, UiModal, Toast } from '@/ui'
import { aiParseCases, createCase } from '@/api'
import type { Domain } from '@/types'
import { VALID_DOMAINS } from '@/types'

const props = defineProps<{
  modelValue: boolean
  domainOptions: { label: string; value: string }[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'imported': []
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
})

const step = ref<'input' | 'results'>('input')
const content = ref('')
const parsing = ref(false)
const importing = ref(false)
const error = ref('')
const parsedCases = ref<{ app_name: string; bundle_name: string; original_content: string; test_steps: string; domain: string }[]>([])
const caseCollapsed = ref<boolean[]>([])
const defaultDomain = ref<string>(VALID_DOMAINS[0])

const DOMAIN_COLORS = ['#4f6ef7', '#e85d04', '#2da44e', '#9333ea', '#d4a72c', '#0891b2', '#dc2626', '#7c3aed']

function getDomainColor(domain: string): string {
  if (!domain) return DOMAIN_COLORS[0]
  let hash = 0
  for (let i = 0; i < domain.length; i++) hash = domain.charCodeAt(i) + ((hash << 5) - hash)
  return DOMAIN_COLORS[Math.abs(hash) % DOMAIN_COLORS.length]
}

watch(visible, (v) => {
  if (v) reset()
})

function reset() {
  content.value = ''
  error.value = ''
  parsedCases.value = []
  caseCollapsed.value = []
  step.value = 'input'
}

function handleClose() {
  reset()
}

async function handleParse() {
  if (!content.value.trim()) return
  parsing.value = true
  error.value = ''
  try {
    const res = await aiParseCases(content.value.trim())
    parsedCases.value = res.cases.map(c => ({
      ...c,
      domain: defaultDomain.value,
    }))
    caseCollapsed.value = res.cases.map(() => false)
    step.value = 'results'
  } catch (err: any) {
    if (err?.code === 'ECONNABORTED' || err?.message?.includes('timeout')) {
      error.value = 'AI 分析超时，请重试或检查模型配置'
    } else if (err?.response?.data?.detail) {
      error.value = err.response.data.detail
    } else if (err?.message) {
      error.value = `请求失败: ${err.message}`
    } else {
      error.value = 'AI 解析失败，请检查后端服务和模型配置'
    }
  } finally {
    parsing.value = false
  }
}

function toggleCollapse(idx: number) {
  caseCollapsed.value[idx] = !caseCollapsed.value[idx]
}

function removeCase(idx: number) {
  parsedCases.value.splice(idx, 1)
  caseCollapsed.value.splice(idx, 1)
}

async function handleImport() {
  if (parsedCases.value.length === 0) return
  importing.value = true
  try {
    let successCount = 0
    for (const c of parsedCases.value) {
      if (!c.app_name || !c.test_steps) continue
      await createCase({
        app_name: c.app_name,
        bundle_name: c.bundle_name || '',
        original_content: c.original_content || c.test_steps.substring(0, 50),
        test_steps: c.test_steps,
        domain: (c.domain || defaultDomain.value) as any,
      })
      successCount++
    }
    Toast.success(`成功导入 ${successCount} 个用例`)
    visible.value = false
    emit('imported')
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '导入失败')
  } finally {
    importing.value = false
  }
}
</script>

<style scoped>
.ai-input-step {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.ai-input-desc {
  font-size: 14px;
  color: var(--text-secondary);
  margin: 0;
}
.ai-import-error {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: rgba(220, 38, 38, 0.08);
  border: 1px solid rgba(220, 38, 38, 0.2);
  border-radius: 8px;
  color: var(--danger);
  font-size: 13px;
}
.ai-results-step {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.ai-results-desc {
  font-size: 14px;
  color: var(--text-secondary);
  margin: 0;
}
.ai-cases-list {
  max-height: 400px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.ai-case-item {
  background: var(--hover-bg);
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  overflow: hidden;
}
.ai-case-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  cursor: pointer;
}
.ai-case-header:hover {
  background: var(--border-subtle);
}
.ai-case-index {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
  min-width: 20px;
}
.ai-case-title {
  flex: 1;
  font-size: 13px;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.domain-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 4px;
  border: 1px solid;
}
.ai-case-remove {
  width: 24px;
  height: 24px;
  border: none;
  background: transparent;
  border-radius: 4px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  transition: all 0.15s;
}
.ai-case-remove:hover {
  background: rgba(220, 38, 38, 0.1);
  color: var(--danger);
}
.ai-case-chevron {
  color: var(--text-muted);
  transition: transform 0.2s;
}
.ai-case-chevron.rotated {
  transform: rotate(180deg);
}
.ai-case-body {
  padding: 12px 14px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.ai-case-columns {
  display: flex;
  gap: 12px;
}
.ai-case-col {
  flex: 1;
}
.ai-case-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.ai-field-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
}
.ai-no-cases {
  text-align: center;
  padding: 40px;
  color: var(--text-muted);
}
</style>
