<template>
  <UiModal v-model="visible" :width="1100" @close="handleClose" class="detail-dialog">
    <template #header>
      <div class="dialog-header">
        <div class="dialog-icon">
          <svg width="18" height="18" viewBox="0 0 14 14" fill="none"><path d="M3 1h8a1 1 0 011 1v10a1 1 0 01-1 1H3a1 1 0 01-1-1V2a1 1 0 011-1z" stroke="currentColor" stroke-width="1.2"/><path d="M5 4h4M5 7h4M5 10h2" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>
        </div>
        <div>
          <h3>测试用例</h3>
          <p class="dialog-sub">查看用例详情和标注信息</p>
        </div>
      </div>
    </template>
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
        <UiInput v-model="form.original_content" type="textarea" :rows="10" placeholder="用例描述" />
      </div>
      <div class="ui-form-item">
        <label class="ui-form-label">测试步骤</label>
        <UiInput v-model="form.test_steps" type="textarea" :rows="10" placeholder="1.打开应用&#10;2.等待页面加载&#10;3.验证功能正常" />
      </div>
    </div>
    <div v-if="data?.uuid" class="detail-section">
      <CaseAnnotationPanel
        ref="annotationPanelRef"
        :case-uuid="data.uuid"
        :annotation="data.annotation"
        :last-run-status="lastRunStatus"
        hide-footer
        @saved="onAnnotationSaved"
      />
    </div>
    <template #footer>
      <UiButton @click="visible = false">取消</UiButton>
      <UiButton type="primary" @click="handleSubmit" :loading="submitting">保存用例</UiButton>
    </template>
  </UiModal>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { UiButton, UiInput, UiSelect, UiModal, Toast } from '@/ui'
import CaseAnnotationPanel from '@/components/CaseAnnotation.vue'
import { updateCase } from '@/api'
import type { CaseItem, CaseAnnotation, CaseExecutionHistory, Domain } from '@/types'

const props = defineProps<{
  modelValue: boolean
  data: CaseItem | null
  executionHistory: Record<string, CaseExecutionHistory>
  domainOptions: { label: string; value: string }[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'annotation-saved': [annotation: CaseAnnotation]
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
const annotationPanelRef = ref<InstanceType<typeof CaseAnnotationPanel> | null>(null)

const lastRunStatus = computed(() => {
  if (!props.data) return undefined
  return props.executionHistory[props.data.test_steps]?.last_run?.status
})

watch(visible, (v) => {
  if (v) populateForm()
})

watch(() => props.data, () => {
  if (visible.value) populateForm()
})

function populateForm() {
  if (props.data) {
    form.value = {
      domain: props.data.domain as Domain,
      app_name: props.data.app_name,
      bundle_name: props.data.bundle_name,
      original_content: props.data.original_content,
      test_steps: props.data.test_steps,
      _source: props.data._source || '',
      _index: props.data._index ?? 0,
    }
  }
}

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
    if (annotationPanelRef.value) {
      await annotationPanelRef.value.handleSave(true)
    }
    Toast.success('用例已更新')
    emit('updated')
    visible.value = false
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '更新失败')
  } finally {
    submitting.value = false
  }
}

function onAnnotationSaved(annotation: CaseAnnotation) {
  emit('annotation-saved', annotation)
}
</script>

<style scoped>
.form-row {
  display: flex;
  gap: 16px;
  margin-bottom: 10px;
}
.form-row :deep(.ui-form-item) {
  margin-bottom: 10px;
}
.form-row-3 > * {
  flex: 1;
  min-width: 0;
}

.form-row-2 > * {
  flex: 1;
}
.detail-section {
  margin-top: 0;
}
.detail-section :deep(.annotation-panel) {
  margin-top: 0;
  padding: 12px 16px;
}
</style>