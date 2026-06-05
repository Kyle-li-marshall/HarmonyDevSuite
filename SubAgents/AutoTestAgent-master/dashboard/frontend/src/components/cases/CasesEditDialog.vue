<template>
  <UiModal v-model="visible" :width="1100" @close="handleClose" class="create-dialog">
    <template #header>
      <div class="dialog-header">
        <div class="dialog-icon">
          <svg width="18" height="18" viewBox="0 0 14 14" fill="none"><path d="M10.5 1.5l2 2L4 12H2v-2l8.5-8.5z" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </div>
        <div>
          <h3>编辑测试用例</h3>
          <p class="dialog-sub">修改用例内容和测试步骤</p>
        </div>
      </div>
    </template>
    <form @submit.prevent>
      <div class="form-row form-row-3">
        <div class="ui-form-item">
          <label class="ui-form-label">领域</label>
          <UiSelect v-model="form.domain" placeholder="选择领域" :options="domainOptions" />
        </div>
        <div class="ui-form-item">
          <label class="ui-form-label">应用名称</label>
          <UiInput v-model="form.app_name" placeholder="如：AICoding助手、抖音、华为商城" />
        </div>
        <div class="ui-form-item">
          <label class="ui-form-label">应用包名</label>
          <UiInput v-model="form.bundle_name" placeholder="如：com.huawei.aicoding" />
        </div>
      </div>
      <div class="form-row form-row-2">
        <div class="ui-form-item">
          <label class="ui-form-label">原始内容</label>
          <UiInput v-model="form.original_content" type="textarea" :rows="16" placeholder="用例描述" />
        </div>
        <div class="ui-form-item">
          <label class="ui-form-label">测试步骤</label>
          <UiInput v-model="form.test_steps" type="textarea" :rows="16" placeholder="1.打开应用&#10;2.等待页面加载&#10;3.验证功能正常" />
        </div>
      </div>
    </form>
    <template #footer>
      <UiButton @click="visible = false">取消</UiButton>
      <UiButton type="primary" @click="handleSubmit" :loading="submitting">保存</UiButton>
    </template>
  </UiModal>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { UiButton, UiInput, UiSelect, UiModal, Toast } from '@/ui'
import { updateCase } from '@/api'
import type { CaseItem, Domain } from '@/types'

const props = defineProps<{
  modelValue: boolean
  caseData: CaseItem | null
  domainOptions: { label: string; value: string }[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'updated': []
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
  _source: '',
  _index: 0,
})

const submitting = ref(false)

watch(visible, (v) => {
  if (v && props.caseData) {
    form.value = {
      domain: props.caseData.domain as Domain,
      app_name: props.caseData.app_name,
      bundle_name: props.caseData.bundle_name,
      original_content: props.caseData.original_content,
      test_steps: props.caseData.test_steps,
      _source: props.caseData._source || '',
      _index: props.caseData._index ?? 0,
    }
  }
})

function handleClose() {
  form.value = { domain: '', app_name: '', bundle_name: '', original_content: '', test_steps: '', _source: '', _index: 0 }
}

async function handleSubmit() {
  if (!form.value.domain || !form.value.app_name || !form.value.test_steps) {
    Toast.error('请填写必要字段')
    return
  }
  submitting.value = true
  try {
    await updateCase(form.value as any)
    Toast.success('用例已更新')
    visible.value = false
    emit('updated')
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '更新失败')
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
</style>
