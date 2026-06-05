<template>
  <UiModal v-model="visible" :width="1100" @close="handleClose" class="create-dialog">
    <template #header>
      <div class="dialog-header">
        <div class="dialog-icon">
          <svg width="18" height="18" viewBox="0 0 14 14" fill="none"><path d="M7 1v12M1 7h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
        </div>
        <div>
          <h3>新建测试用例</h3>
          <p class="dialog-sub">填写用例信息，创建到 testcases 目录</p>
        </div>
      </div>
    </template>
    <form @submit.prevent @focusin="closeAllDropdowns">
      <div class="form-row form-row-3">
        <div class="ui-form-item">
          <label class="ui-form-label">领域</label>
          <UiSelect v-model="form.domain" placeholder="选择领域" :options="domainOptions" />
          <div v-if="formErrors.domain" class="ui-form-error">{{ formErrors.domain }}</div>
        </div>
        <div class="ui-form-item">
          <label class="ui-form-label">应用名称</label>
          <div class="autocomplete-wrap" ref="appNameWrap" @click="appNameOpen = true">
            <UiInput v-model="form.app_name" placeholder="如：AICoding助手、抖音、华为商城" />
            <div v-if="appNameOpen && filteredAppNames.length" class="autocomplete-dropdown">
              <div v-for="name in filteredAppNames" :key="name" class="autocomplete-option"
                @mousedown.prevent="selectAppName(name)">{{ name }}</div>
            </div>
          </div>
          <div v-if="formErrors.app_name" class="ui-form-error">{{ formErrors.app_name }}</div>
        </div>
        <div class="ui-form-item">
          <label class="ui-form-label">应用包名</label>
          <div class="autocomplete-wrap" ref="bundleNameWrap" @click="bundleNameOpen = true">
            <UiInput v-model="form.bundle_name" placeholder="如：com.huawei.aicoding" />
            <div v-if="bundleNameOpen && filteredBundleNames.length" class="autocomplete-dropdown">
              <div v-for="name in filteredBundleNames" :key="name" class="autocomplete-option"
                @mousedown.prevent="selectBundleName(name)">{{ name }}</div>
            </div>
          </div>
          <div v-if="formErrors.bundle_name" class="ui-form-error">{{ formErrors.bundle_name }}</div>
        </div>
      </div>
      <div class="form-row form-row-2">
        <div class="ui-form-item">
          <label class="ui-form-label">原始内容</label>
          <UiInput v-model="form.original_content" type="textarea" :rows="16" placeholder="用例描述，如：验证首页视频自动播放" />
          <div v-if="formErrors.original_content" class="ui-form-error">{{ formErrors.original_content }}</div>
        </div>
        <div class="ui-form-item">
          <label class="ui-form-label">测试步骤</label>
          <UiInput v-model="form.test_steps" type="textarea" :rows="16" placeholder="1.打开应用&#10;2.等待页面加载&#10;3.验证功能正常" />
          <div v-if="formErrors.test_steps" class="ui-form-error">{{ formErrors.test_steps }}</div>
        </div>
      </div>
    </form>
    <template #footer>
      <UiButton @click="visible = false">取消</UiButton>
      <UiButton type="primary" @click="handleSubmit" :loading="submitting" :disabled="!canSubmit">创建</UiButton>
    </template>
  </UiModal>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { UiButton, UiInput, UiSelect, UiModal, Toast } from '@/ui'
import { createCase, listCases } from '@/api'
import type { Domain, CaseItem } from '@/types'

const props = defineProps<{
  modelValue: boolean
  domainOptions: { label: string; value: string }[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'created': []
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
})

const form = ref({
  domain: '' as Domain | '',
  app_name: '',
  bundle_name: '',
  original_content: '',
  test_steps: '',
})

const formErrors = ref<Record<string, string>>({})
const submitting = ref(false)
const allCases = ref<CaseItem[]>([])

const appNameOpen = ref(false)
const bundleNameOpen = ref(false)
const appNameWrap = ref<HTMLElement>()
const bundleNameWrap = ref<HTMLElement>()

const appNameSuggestions = computed(() => {
  const names = new Set<string>()
  for (const c of allCases.value) {
    if (c.app_name) names.add(c.app_name)
  }
  return [...names].sort()
})

const bundleNameSuggestions = computed(() => {
  const names = new Set<string>()
  for (const c of allCases.value) {
    if (c.bundle_name) names.add(c.bundle_name)
  }
  return [...names].sort()
})

const filteredAppNames = computed(() => {
  const q = form.value.app_name.toLowerCase()
  if (!q) return appNameSuggestions.value
  return appNameSuggestions.value.filter(n => n.toLowerCase().includes(q))
})

const filteredBundleNames = computed(() => {
  const q = form.value.bundle_name.toLowerCase()
  if (!q) return bundleNameSuggestions.value
  return bundleNameSuggestions.value.filter(n => n.toLowerCase().includes(q))
})

function selectAppName(name: string) {
  form.value.app_name = name
  appNameOpen.value = false
}

function selectBundleName(name: string) {
  form.value.bundle_name = name
  bundleNameOpen.value = false
}

watch(() => form.value.app_name, () => {
  appNameOpen.value = true
})

watch(() => form.value.bundle_name, () => {
  bundleNameOpen.value = true
})

function closeAllDropdowns() {
  appNameOpen.value = false
  bundleNameOpen.value = false
}

function handleClickOutside(e: MouseEvent) {
  if (appNameWrap.value && !appNameWrap.value.contains(e.target as Node)) appNameOpen.value = false
  if (bundleNameWrap.value && !bundleNameWrap.value.contains(e.target as Node)) bundleNameOpen.value = false
}

onMounted(() => document.addEventListener('click', handleClickOutside))
onBeforeUnmount(() => document.removeEventListener('click', handleClickOutside))

const canSubmit = computed(() => {
  return !!(form.value.domain && form.value.app_name && form.value.bundle_name && form.value.original_content && form.value.test_steps)
})

watch(visible, async (v) => {
  if (v) {
    resetForm()
    if (allCases.value.length === 0) {
      try {
        allCases.value = await listCases()
      } catch (err) {
        console.warn('Failed to load cases for suggestions:', err)
      }
    }
  }
})

function resetForm() {
  form.value = { domain: '', app_name: '', bundle_name: '', original_content: '', test_steps: '' }
  formErrors.value = {}
}

function handleClose() {
  resetForm()
}

function validateForm(): boolean {
  const errors: Record<string, string> = {}
  if (!form.value.domain) errors.domain = '请选择领域'
  if (!form.value.app_name) errors.app_name = '请输入应用名称'
  if (!form.value.bundle_name) errors.bundle_name = '请输入应用包名'
  if (!form.value.original_content) errors.original_content = '请输入原始内容'
  if (!form.value.test_steps) errors.test_steps = '请输入测试步骤'
  formErrors.value = errors
  return Object.keys(errors).length === 0
}

async function handleSubmit() {
  if (!validateForm()) return
  submitting.value = true
  try {
    await createCase(form.value as any)
    Toast.success('用例创建成功')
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
.form-row {
  display: flex;
  gap: 16px;
  margin-bottom: 16px;
}
.form-row-3 > * {
  flex: 1;
}
.form-row-2 > * {
  flex: 1;
}
.create-dialog :deep(.ui-input)::placeholder {
  color: var(--text-muted, #b0b8c1);
  opacity: 1;
}
.autocomplete-wrap {
  position: relative;
}
.autocomplete-dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  right: 0;
  margin-top: 4px;
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(0,0,0,0.12);
  z-index: 200;
  max-height: 200px;
  overflow-y: auto;
  padding: 4px;
}
.autocomplete-option {
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 14px;
  color: var(--text-primary);
  cursor: pointer;
  transition: background 0.12s;
}
.autocomplete-option:hover {
  background: var(--hover-bg);
}
</style>
