<template>
  <UiModal v-model="visible" :width="900" class="create-dialog comparison-dialog" @close="handleClose">
    <template #header>
      <div class="dialog-header">
        <div class="dialog-icon">
          <svg width="18" height="18" viewBox="0 0 14 14" fill="none"><path d="M2 4h4v6H2V4zm6-2h4v10H8V2z" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </div>
        <div>
          <h3>新建对比任务</h3>
          <p class="dialog-sub">配置多个变体，对比不同提示词或模型参数的效果</p>
        </div>
      </div>
    </template>

    <form @submit.prevent class="dialog-form">
      <div class="ui-form-item">
        <label class="ui-form-label">对比组名称</label>
        <UiInput v-model="form.group_name" placeholder="例如：Prompt v1.0 vs v2.0" />
      </div>

      <div class="variant-section">
        <div class="variant-header">
          <h4>变体配置 ({{ form.variants.length }})</h4>
          <UiButton size="small" @click="addVariant">添加变体</UiButton>
        </div>

        <div v-for="(variant, idx) in form.variants" :key="idx" class="variant-item">
          <div class="variant-row">
            <div class="variant-name-field">
              <UiInput v-model="variant.variant_name" placeholder="变体名称" />
              <span v-if="duplicateNames.has(variant.variant_name) && variant.variant_name" class="field-error">名称重复</span>
            </div>
            <UiSelect
              v-model="variant.prompt_version"
              :options="promptVersionOptions"
              placeholder="提示词版本（默认）"
              clearable
              size="small"
              class="variant-select"
            />
            <UiButton size="small" text @click="toggleOverrides(idx)">
              {{ expandedOverrides.has(idx) ? '收起参数' : '模型参数' }}
            </UiButton>
            <UiButton size="small" text @click="removeVariant(idx)" :disabled="form.variants.length <= 2">
              删除
            </UiButton>
          </div>
          <div v-if="expandedOverrides.has(idx)" class="variant-overrides">
            <div class="override-row">
              <div class="override-field">
                <label class="override-label">模型名称</label>
                <UiInput v-model="variant.model_overrides.unified_model_name" placeholder="可选，留空使用默认" />
              </div>
            </div>
            <div class="override-row">
              <div class="override-field override-field-sm">
                <label class="override-label">Temperature</label>
                <input type="number" class="ui-input" v-model.number="variant.model_overrides.unified_temperature"
                  placeholder="默认" min="0" max="2" step="0.1" />
              </div>
              <div class="override-field override-field-sm">
                <label class="override-label">Top P</label>
                <input type="number" class="ui-input" v-model.number="variant.model_overrides.unified_top_p"
                  placeholder="默认" min="0" max="1" step="0.1" />
              </div>
              <div class="override-field override-field-sm">
                <label class="override-label">Freq Penalty</label>
                <input type="number" class="ui-input" v-model.number="variant.model_overrides.unified_frequency_penalty"
                  placeholder="默认" min="-2" max="2" step="0.1" />
              </div>
            </div>
          </div>
        </div>
      </div>
    </form>

    <div class="picker-section">
      <div class="picker-section-header">
        <h4>测试用例</h4>
        <span class="picker-stats">已选 <strong>{{ selectedKeys.size }}</strong> / {{ filteredCases.length }}</span>
      </div>
      <div class="picker-toolbar">
        <UiSelect v-model="domainFilter" @change="onFilterChange" placeholder="全部领域" clearable size="small" class="picker-select" :options="domains.map(d => ({ label: d, value: d }))" />
        <UiSelect v-model="appFilter" @change="onFilterChange" placeholder="全部应用" clearable size="small" class="picker-select" :options="apps.map(a => ({ label: a, value: a }))" />
        <UiButton size="small" text @click="selectAllFiltered">全选当前</UiButton>
        <UiButton size="small" text @click="clearSelection">清空</UiButton>
      </div>
      <div class="picker-table-wrap">
        <table class="ui-table picker-table">
          <thead>
            <tr>
              <th style="width:40px"></th>
              <th style="width:140px">应用</th>
              <th style="width:120px">领域</th>
              <th>原始内容</th>
              <th>测试步骤</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in filteredCases"
              :key="`${row._source}_${row._index}`"
              :class="{ 'picker-row-checked': selectedKeys.has(`${row._source}_${row._index}`) }"
              @click="toggleRow(row)"
            >
              <td>
                <UiCheckbox :model-value="selectedKeys.has(`${row._source}_${row._index}`)" @click.stop @change="toggleRow(row)" />
              </td>
              <td><UiTag size="small">{{ row.app_name }}</UiTag></td>
              <td><span class="domain-label">{{ row.domain }}</span></td>
              <td><span class="truncate-cell">{{ row.original_content }}</span></td>
              <td><span class="truncate-cell muted">{{ row.test_steps }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <template #footer>
      <UiButton @click="visible = false">取消</UiButton>
      <UiButton type="primary" :loading="submitting" :disabled="!canSubmit" @click="handleSubmit">
        {{ submitting ? '创建中...' : `创建对比 (${form.variants.length} 变体)` }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup lang="ts">
import { ref, computed, watch, reactive } from 'vue'
import { UiButton, UiInput, UiSelect, UiCheckbox, UiTag, UiModal, Toast } from '@/ui'
import { listCases, listDomains, listApps, getPromptVersions, createComparisonGroup } from '@/api'
import type { CaseItem, VariantConfig, ComparisonGroupRequest } from '@/types'

interface VariantForm {
  variant_name: string
  prompt_version: string
  model_overrides: {
    unified_model_name: string
    unified_temperature: number | undefined
    unified_top_p: number | undefined
    unified_frequency_penalty: number | undefined
  }
}

const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'created': []
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
})

const form = reactive<{ group_name: string; variants: VariantForm[] }>({
  group_name: '',
  variants: [
    createEmptyVariant('Variant A'),
    createEmptyVariant('Variant B'),
  ],
})

const promptVersions = ref<string[]>([])
const promptVersionOptions = computed(() =>
  promptVersions.value.map(v => ({ label: v, value: v }))
)

const allCases = ref<CaseItem[]>([])
const domains = ref<string[]>([])
const apps = ref<string[]>([])
const domainFilter = ref('')
const appFilter = ref('')
const selectedKeys = ref<Set<string>>(new Set())
const submitting = ref(false)
const expandedOverrides = ref<Set<number>>(new Set())

const filteredCases = computed(() => {
  return allCases.value.filter(c => {
    if (domainFilter.value && c.domain !== domainFilter.value) return false
    if (appFilter.value && c.app_name !== appFilter.value) return false
    return true
  })
})

const duplicateNames = computed(() => {
  const counts = new Map<string, number>()
  form.variants.forEach(v => {
    if (v.variant_name) counts.set(v.variant_name, (counts.get(v.variant_name) || 0) + 1)
  })
  const dupes = new Set<string>()
  counts.forEach((count, name) => { if (count > 1) dupes.add(name) })
  return dupes
})

const canSubmit = computed(() => {
  if (!form.group_name.trim()) return false
  if (form.variants.length < 2) return false
  if (duplicateNames.value.size > 0) return false
  if (form.variants.some(v => !v.variant_name.trim())) return false
  if (selectedKeys.value.size === 0) return false
  return true
})

watch(visible, async (v) => {
  if (v) {
    resetForm()
    try {
      const [cases, doms, appList, versions] = await Promise.all([
        listCases(),
        listDomains(),
        listApps(),
        getPromptVersions(),
      ])
      allCases.value = cases
      domains.value = doms
      apps.value = appList
      promptVersions.value = versions
    } catch (err) {
      console.error('加载数据失败:', err)
      Toast.error('加载数据失败')
    }
  }
})

function createEmptyVariant(name: string = ''): VariantForm {
  return {
    variant_name: name,
    prompt_version: '',
    model_overrides: {
      unified_model_name: '',
      unified_temperature: undefined,
      unified_top_p: undefined,
      unified_frequency_penalty: undefined,
    },
  }
}

function resetForm() {
  form.group_name = ''
  form.variants = [createEmptyVariant('Variant A'), createEmptyVariant('Variant B')]
  domainFilter.value = ''
  appFilter.value = ''
  selectedKeys.value = new Set()
  expandedOverrides.value = new Set()
}

function handleClose() {
  resetForm()
}

function addVariant() {
  const idx = form.variants.length + 1
  form.variants.push(createEmptyVariant(`Variant ${String.fromCharCode(64 + idx)}`))
}

function removeVariant(idx: number) {
  if (form.variants.length <= 2) return
  form.variants.splice(idx, 1)
  const next = new Set(expandedOverrides.value)
  next.delete(idx)
  expandedOverrides.value = next
}

function toggleOverrides(idx: number) {
  const next = new Set(expandedOverrides.value)
  if (next.has(idx)) next.delete(idx)
  else next.add(idx)
  expandedOverrides.value = next
}

function toggleRow(c: CaseItem) {
  const key = `${c._source}_${c._index}`
  const next = new Set(selectedKeys.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  selectedKeys.value = next
}

function selectAllFiltered() {
  const next = new Set(selectedKeys.value)
  filteredCases.value.forEach(c => next.add(`${c._source}_${c._index}`))
  selectedKeys.value = next
}

function clearSelection() {
  selectedKeys.value = new Set()
}

function onFilterChange() {
  const filteredKeys = new Set(filteredCases.value.map(c => `${c._source}_${c._index}`))
  const next = new Set<string>()
  selectedKeys.value.forEach(k => { if (filteredKeys.has(k)) next.add(k) })
  selectedKeys.value = next
}

function buildVariantConfig(v: VariantForm): VariantConfig {
  const config: VariantConfig = { variant_name: v.variant_name.trim() }
  if (v.prompt_version) config.prompt_version = v.prompt_version

  const overrides: VariantConfig['model_overrides'] = {}
  let hasOverrides = false
  if (v.model_overrides.unified_model_name) {
    overrides.unified_model_name = v.model_overrides.unified_model_name
    hasOverrides = true
  }
  if (v.model_overrides.unified_temperature !== undefined) {
    overrides.unified_temperature = v.model_overrides.unified_temperature
    hasOverrides = true
  }
  if (v.model_overrides.unified_top_p !== undefined) {
    overrides.unified_top_p = v.model_overrides.unified_top_p
    hasOverrides = true
  }
  if (v.model_overrides.unified_frequency_penalty !== undefined) {
    overrides.unified_frequency_penalty = v.model_overrides.unified_frequency_penalty
    hasOverrides = true
  }
  if (hasOverrides) config.model_overrides = overrides

  return config
}

async function handleSubmit() {
  if (!canSubmit.value || submitting.value) return
  submitting.value = true
  try {
    const selected = allCases.value.filter(c => selectedKeys.value.has(`${c._source}_${c._index}`))
    const casesData = selected.map(c => ({
      uuid: c.uuid, app_name: c.app_name, bundle_name: c.bundle_name,
      original_content: c.original_content, test_steps: c.test_steps, domain: c.domain,
    }))
    const task = selected.map(c => c.test_steps).join('\n')
    const sourceCases = selected.map(c => c.uuid).filter((u): u is string => !!u)

    const request: ComparisonGroupRequest = {
      group_name: form.group_name.trim(),
      variants: form.variants.map(buildVariantConfig),
      task,
      task_name: form.group_name.trim(),
      cases: casesData,
      source_cases: sourceCases,
    }

    await createComparisonGroup(request)
    Toast.success('对比组已创建')
    visible.value = false
    emit('created')
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '创建对比组失败')
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.dialog-form {
  margin-bottom: 16px;
}

.variant-section {
  margin-top: 12px;
}
.variant-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.variant-header h4 {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0;
}
.variant-item {
  background: var(--hover-bg);
  border-radius: 8px;
  padding: 12px;
  margin-bottom: 8px;
}
.variant-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.variant-name-field {
  flex: 1;
  min-width: 0;
}
.field-error {
  display: block;
  font-size: 12px;
  color: var(--danger);
  margin-top: 2px;
}
.variant-select {
  width: 180px;
  flex-shrink: 0;
}
.variant-overrides {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--border-subtle);
}
.override-row {
  display: flex;
  gap: 10px;
  margin-bottom: 8px;
}
.override-row:last-child {
  margin-bottom: 0;
}
.override-field {
  flex: 1;
  min-width: 0;
}
.override-field-sm {
  flex: 0 0 140px;
}
.override-label {
  display: block;
  font-size: 12px;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.picker-section {
  margin-top: 8px;
}
.picker-section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.picker-section-header h4 {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0;
}
.picker-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.picker-select {
  width: 140px;
}
.picker-stats {
  font-size: 13px;
  color: var(--text-muted);
}
.picker-stats strong {
  color: var(--accent);
}
.picker-table-wrap {
  max-height: 280px;
  overflow-y: auto;
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
}
.picker-table {
  width: 100%;
}
.truncate-cell {
  display: block;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.truncate-cell.muted {
  color: var(--text-muted);
}
.domain-label {
  font-size: 12px;
  color: var(--text-secondary);
}
:deep(.picker-row-checked) {
  background: var(--accent-soft);
}
</style>
