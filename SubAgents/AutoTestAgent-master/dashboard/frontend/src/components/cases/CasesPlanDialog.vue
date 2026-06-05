<template>
  <UiModal v-model="visible" title="添加到执行计划" :width="480" @close="handleClose">
    <p class="plan-dialog-sub">将已选 {{ selectedCount }} 个用例添加到新的用例集</p>
    <form @submit.prevent class="plan-dialog-form">
      <div class="ui-form-item">
        <label class="ui-form-label">分类名称</label>
        <UiInput v-model="category" placeholder="例如: webview，将生成 webview.json" />
      </div>
    </form>
    <template #footer>
      <UiButton @click="visible = false">取消</UiButton>
      <UiButton type="primary" :loading="submitting" :disabled="!category.trim()" @click="handleSubmit">
        {{ submitting ? '添加中...' : `添加 ${selectedCount} 个用例` }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { UiButton, UiInput, UiModal, Toast } from '@/ui'
import { createPlanResource } from '@/api'
import type { CaseItem } from '@/types'

const props = defineProps<{
  modelValue: boolean
  selectedCases: CaseItem[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'added': []
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
})

const category = ref('')
const submitting = ref(false)

const selectedCount = computed(() => props.selectedCases.length)

watch(visible, (v) => {
  if (v) category.value = ''
})

function handleClose() {
  category.value = ''
}

async function handleSubmit() {
  if (!category.value.trim() || props.selectedCases.length === 0) return
  submitting.value = true
  try {
    const casesData = props.selectedCases.map(c => ({
      uuid: c.uuid,
      app_name: c.app_name,
      bundle_name: c.bundle_name,
      original_content: c.original_content,
      test_steps: c.test_steps,
      domain: c.domain,
    }))
    await createPlanResource({
      category: category.value.trim(),
      cases: casesData,
    })
    Toast.success(`已将 ${casesData.length} 个用例添加到「${category.value.trim()}」`)
    visible.value = false
    emit('added')
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '添加到执行计划失败')
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.plan-dialog-sub {
  font-size: 14px;
  color: var(--text-secondary);
  margin: 0 0 16px;
}
.plan-dialog-form {
  margin-top: 8px;
}
</style>
