<template>
  <UiModal v-model="visible" :width="860" class="create-dialog" @close="handleClose">
    <template #header>
      <div class="dialog-header">
        <div class="dialog-icon">
          <svg width="18" height="18" viewBox="0 0 14 14" fill="none"><path d="M7 1v12M1 7h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
        </div>
        <div>
          <h3>新增用例集</h3>
          <p class="dialog-sub">从测试用例中挑选用例，创建到 resources/plans 目录</p>
        </div>
      </div>
    </template>
    <form @submit.prevent class="dialog-form">
      <div class="ui-form-item">
        <label class="ui-form-label">分类名称</label>
        <UiInput v-model="category" placeholder="例如: webview，将生成 webview.json" />
      </div>
    </form>
    <div class="picker-section">
      <div class="picker-toolbar">
        <UiSelect v-model="domain" @change="onFilterChange" placeholder="全部领域" clearable size="small" class="picker-select" :options="domains.map(d => ({ label: d, value: d }))" />
        <UiSelect v-model="app" @change="onFilterChange" placeholder="全部应用" clearable size="small" class="picker-select" :options="apps.map(a => ({ label: a, value: a }))" />
        <span class="picker-stats">已选 <strong>{{ selectedKeys.size }}</strong> / {{ filteredCases.length }}</span>
        <UiButton size="small" text @click="selectAllFiltered" title="选择当前筛选条件下的所有用例">全选当前</UiButton>
        <UiButton size="small" text @click="clearSelection" title="清空已选择的用例">清空</UiButton>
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
      <UiButton @click="visible = false" title="取消并关闭对话框">取消</UiButton>
      <UiButton type="primary" :loading="submitting" :disabled="!category || selectedKeys.size === 0" @click="handleSubmit" title="创建用例集到 resources/plans 目录">
        {{ submitting ? '创建中...' : `创建用例集 (${selectedKeys.size})` }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { UiButton, UiInput, UiSelect, UiCheckbox, UiTag, UiModal, Toast } from '@/ui'
import { listCases, listDomains, listApps, createPlanResource } from '@/api'
import type { CaseItem, CreatePlanResourceRequest } from '@/types'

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

const category = ref('')
const allCases = ref<CaseItem[]>([])
const domains = ref<string[]>([])
const apps = ref<string[]>([])
const domain = ref('')
const app = ref('')
const selectedKeys = ref<Set<string>>(new Set())
const submitting = ref(false)

const filteredCases = computed(() => {
  return allCases.value.filter(c => {
    if (domain.value && c.domain !== domain.value) return false
    if (app.value && c.app_name !== app.value) return false
    return true
  })
})

watch(visible, async (v) => {
  if (v) {
    resetForm()
    try {
      allCases.value = await listCases()
      domains.value = await listDomains()
      apps.value = await listApps()
    } catch (err) {
      console.error('加载用例失败:', err)
      Toast.error('加载用例失败')
    }
  }
})

function resetForm() {
  category.value = ''
  domain.value = ''
  app.value = ''
  selectedKeys.value = new Set()
}

function handleClose() {
  resetForm()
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
  if (!domain.value && !app.value) {
    listCases().then(c => { allCases.value = c }).catch((err) => {
      console.error('加载用例失败:', err)
      Toast.error('加载用例失败')
    })
  }
  const filteredKeys = new Set(filteredCases.value.map(c => `${c._source}_${c._index}`))
  const next = new Set<string>()
  selectedKeys.value.forEach(k => { if (filteredKeys.has(k)) next.add(k) })
  selectedKeys.value = next
}

async function handleSubmit() {
  if (!category.value || submitting.value || selectedKeys.value.size === 0) return
  submitting.value = true
  try {
    const selected = allCases.value.filter(c => selectedKeys.value.has(`${c._source}_${c._index}`))
    const casesData = selected.map(c => ({
      uuid: c.uuid, app_name: c.app_name, bundle_name: c.bundle_name,
      original_content: c.original_content, test_steps: c.test_steps, domain: c.domain,
    }))
    const request: CreatePlanResourceRequest = { category: category.value, cases: casesData }
    await createPlanResource(request)
    Toast.success('用例集创建成功')
    visible.value = false
    emit('created')
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '创建失败')
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.dialog-form {
  margin-bottom: 16px;
}
.picker-section {
  margin-top: 8px;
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
  margin-left: auto;
}
.picker-stats strong {
  color: var(--accent);
}
.picker-table-wrap {
  max-height: 320px;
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
