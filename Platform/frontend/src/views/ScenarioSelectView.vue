<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElForm, ElFormItem, ElInput, ElButton, ElDialog, ElMessage } from 'element-plus'
import { getScenarios, createTask, startTask } from '../api'
import type { Scenario } from '../types'
import ScenarioCard from '../components/ScenarioCard.vue'

const router = useRouter()
const route = useRoute()
const scenarios = ref<Scenario[]>([])
const selectedScenario = ref<Scenario | null>(null)
const showDialog = ref(false)
const loading = ref(true)

const form = ref({
  android_project_path: '',
  target_project_path: '',
  assets_output_path: '',
  max_rounds_review: 2,
  max_rounds_test: 2,
  skip_test: false,
})

onMounted(async () => {
  try {
    const res = await getScenarios()
    scenarios.value = res.data
    const selectId = route.query.select as string
    if (selectId) {
      const s = scenarios.value.find(sc => sc.id === selectId)
      if (s) selectScenario(s)
    }
  } catch (e) { console.error(e) }
  finally { loading.value = false }
})

function selectScenario(s: Scenario) {
  selectedScenario.value = s
  if (s.pipeline.custom) {
    router.push({ name: 'orchestrate' })
    return
  }
  showDialog.value = true
}

async function submitTask() {
  if (!selectedScenario.value) return
  if (!form.value.android_project_path || !form.value.target_project_path) {
    ElMessage.warning('请填写项目路径')
    return
  }
  try {
    const res = await createTask({
      scenario_id: selectedScenario.value.id,
      android_project_path: form.value.android_project_path,
      target_project_path: form.value.target_project_path,
      assets_output_path: form.value.assets_output_path || undefined,
      max_rounds_review: form.value.max_rounds_review,
      max_rounds_test: form.value.max_rounds_test,
      skip_test: form.value.skip_test,
    })
    await startTask(res.data.id)
    showDialog.value = false
    ElMessage.success('任务已创建并启动')
    router.push({ name: 'pipeline', params: { taskId: res.data.id } })
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '创建失败')
  }
}
</script>

<template>
  <div class="p-6 max-w-[1200px] mx-auto">
    <div class="mb-8">
      <h2 class="text-2xl font-bold text-gray-800">选择转换场景</h2>
      <p class="text-sm text-gray-500 mt-1">支持预设场景快速启动，也支持自主编排</p>
    </div>
    <div v-if="loading" class="text-center py-20 text-gray-400">加载中...</div>
    <div v-else class="grid grid-cols-2 lg:grid-cols-3 gap-5">
      <ScenarioCard v-for="s in scenarios" :key="s.id" :scenario="s"
        :selected="selectedScenario?.id === s.id" @click="selectScenario(s)" />
    </div>
    <el-dialog v-model="showDialog" :title="`配置 — ${selectedScenario?.name || ''}`" width="520px" :close-on-click-modal="false">
      <el-form label-position="top">
        <el-form-item label="Android 源项目路径" required>
          <el-input v-model="form.android_project_path" placeholder="/path/to/android" />
        </el-form-item>
        <el-form-item label="目标项目路径" required>
          <el-input v-model="form.target_project_path" placeholder="/path/to/harmonyos" />
        </el-form-item>
        <el-form-item label="输出目录">
          <el-input v-model="form.assets_output_path" placeholder="/path/to/output (可选)" />
        </el-form-item>
        <div v-if="selectedScenario?.id === 'android-to-arkts'" class="grid grid-cols-2 gap-4 mt-2">
          <el-form-item label="审查循环轮次">
            <el-input v-model.number="form.max_rounds_review" type="number" :min="1" />
          </el-form-item>
          <el-form-item label="自测循环轮次">
            <el-input v-model.number="form.max_rounds_test" type="number" :min="1" />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="showDialog = false">取消</el-button>
        <el-button type="primary" @click="submitTask" class="!bg-[#1a1a2e]">创建并启动</el-button>
      </template>
    </el-dialog>
  </div>
</template>