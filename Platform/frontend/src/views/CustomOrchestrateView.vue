<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElButton, ElInput, ElDialog, ElTag, ElMessage } from 'element-plus'
import { createCustomTask, startTask } from '../api'
import type { CustomNodeTemplate } from '../types'
import NodeLibrary from '../components/NodeLibrary.vue'

const router = useRouter()
const customNodes = ref<CustomNodeTemplate[]>([])
const selectedNode = ref<CustomNodeTemplate | null>(null)
const showConfigDialog = ref(false)

const availableSkills = [
  'hmos-spec-generate', 'hmos-resources-convert', 'hmos-batch-ui-align',
  'hmos-incremental-ui-align', 'hmos-fix-build-errors', 'hmos-convert-pipeline',
  'hmos-integration-test', 'android-project-analyst-team', 'android-to-kmp-migrator-team',
  'kmp-test-validator-team',
]
const availableSubagents = ['AutoTestAgent']

const nodeTemplates: CustomNodeTemplate[] = [
  { id: 'spec-generate', name: '需求分析', skill: 'hmos-spec-generate', subagent_type: null, description: '分析Android项目，生成规格说明书', is_loop: false, max_rounds: 1 },
  { id: 'resources-convert', name: '资源转换', skill: 'hmos-resources-convert', subagent_type: null, description: '转换资源文件', is_loop: false, max_rounds: 1 },
  { id: 'ui-align', name: '方案设计 & UI转换', skill: 'hmos-batch-ui-align', subagent_type: null, description: 'UI映射与转换', is_loop: false, max_rounds: 1 },
  { id: 'build-fix', name: '编译构建', skill: 'hmos-fix-build-errors', subagent_type: null, description: '修复构建错误', is_loop: false, max_rounds: 1 },
  { id: 'review-loop', name: '代码审查循环', skill: null, subagent_type: null, description: '审查→修复→重建循环', is_loop: true, max_rounds: 2 },
  { id: 'test-loop', name: '自测循环', skill: null, subagent_type: 'AutoTestAgent', description: '自测→修复→重建循环', is_loop: true, max_rounds: 2 },
  { id: 'analyze', name: '需求分析(KMP)', skill: 'android-project-analyst-team', subagent_type: null, description: '7角色并行分析', is_loop: false, max_rounds: 1 },
  { id: 'migrate', name: '迁移实现(KMP)', skill: 'android-to-kmp-migrator-team', subagent_type: null, description: '10角色迁移管道', is_loop: false, max_rounds: 1 },
  { id: 'validate', name: '验证(KMP)', skill: 'kmp-test-validator-team', subagent_type: null, description: '9角色验证管道', is_loop: false, max_rounds: 1 },
  { id: 'auto-test', name: '自动测试', skill: null, subagent_type: 'AutoTestAgent', description: '自动测试执行', is_loop: false, max_rounds: 1 },
]

const form = ref({
  android_project_path: '',
  target_project_path: '',
  assets_output_path: '',
})

function addNode(template: CustomNodeTemplate) {
  customNodes.value.push({ ...template, id: `${template.id}-${Date.now()}` })
}

function removeNode(index: number) {
  customNodes.value.splice(index, 1)
}

function moveNode(from: number, to: number) {
  const item = customNodes.value.splice(from, 1)[0]
  customNodes.value.splice(to, 0, item)
}

async function submitCustomTask() {
  if (!form.value.android_project_path || !form.value.target_project_path) {
    ElMessage.warning('请填写项目路径')
    return
  }
  if (customNodes.value.length === 0) {
    ElMessage.warning('请至少添加一个节点')
    return
  }
  try {
    const res = await createCustomTask({
      android_project_path: form.value.android_project_path,
      target_project_path: form.value.target_project_path,
      assets_output_path: form.value.assets_output_path || undefined,
      nodes: customNodes.value,
    })
    await startTask(res.data.id)
    showConfigDialog.value = false
    ElMessage.success('任务已创建')
    router.push({ name: 'pipeline', params: { taskId: res.data.id } })
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '创建失败')
  }
}
</script>

<template>
  <div class="p-6 max-w-[1200px] mx-auto">
    <div class="mb-8">
      <h2 class="text-2xl font-bold text-gray-800">自主编排</h2>
      <p class="text-sm text-gray-500 mt-1">从节点库添加节点，自由组合转换流程</p>
    </div>
    <div class="flex gap-6">
      <div class="w-[200px] shrink-0">
        <NodeLibrary :templates="nodeTemplates" :available-skills="availableSkills" :available-subagents="availableSubagents" @add="addNode" />
      </div>
      <div class="flex-1 min-w-0">
        <div class="bg-white rounded-xl shadow-sm border border-gray-100 p-4 min-h-[400px]">
          <div v-if="customNodes.length === 0" class="text-center py-16 text-gray-300">
            <div class="text-4xl mb-3">⬇</div>
            <p>从左侧添加节点到此处</p>
          </div>
          <div v-else class="space-y-2">
            <div v-for="(node, index) in customNodes" :key="node.id"
              @click="selectedNode = node"
              :class="[
                'flex items-center gap-3 px-4 py-3 rounded-lg border transition-all cursor-pointer',
                selectedNode?.id === node.id ? 'border-blue-400 bg-blue-50 shadow-md' : 'border-gray-200 hover:border-blue-300 hover:shadow-sm',
              ]"
              draggable="true"
              @dragstart="" @dragend="" @dragover.prevent @drop=""
            >
              <div :class="[
                'w-7 h-7 rounded-full flex items-center justify-center text-white text-xs font-bold',
                node.is_loop ? 'bg-purple-500' : node.subagent_type ? 'bg-orange-500' : 'bg-[#1a1a2e]',
              ]">{{ index + 1 }}</div>
              <div class="flex-1 min-w-0">
                <div class="text-sm font-medium text-gray-700">{{ node.name }}</div>
                <div class="text-xs text-gray-400 truncate">{{ node.description }}</div>
              </div>
              <el-tag v-if="node.is_loop" size="small" type="warning">循环</el-tag>
              <el-tag v-if="node.subagent_type" size="small" type="info">{{ node.subagent_type }}</el-tag>
              <el-button size="small" circle type="danger" @click.stop="removeNode(index)">✕</el-button>
            </div>
          </div>
          <div v-if="customNodes.length > 0" class="mt-4 flex justify-end">
            <el-button type="primary" @click="showConfigDialog = true" class="!bg-[#1a1a2e]">
              创建任务 ({{ customNodes.length }} 节点)
            </el-button>
          </div>
        </div>
      </div>
    </div>
    <el-dialog v-model="showConfigDialog" title="配置自定义任务" width="520px" :close-on-click-modal="false">
      <el-form label-position="top">
        <el-form-item label="Android 源项目路径" required>
          <el-input v-model="form.android_project_path" placeholder="/path/to/android" />
        </el-form-item>
        <el-form-item label="目标项目路径" required>
          <el-input v-model="form.target_project_path" placeholder="/path/to/target" />
        </el-form-item>
        <el-form-item label="输出目录">
          <el-input v-model="form.assets_output_path" placeholder="/path/to/output (可选)" />
        </el-form-item>
      </el-form>
      <div class="mb-4">
        <h4 class="text-sm font-medium text-gray-600 mb-2">节点顺序</h4>
        <div class="flex flex-wrap gap-2">
          <el-tag v-for="node in customNodes" :key="node.id" size="small">{{ node.name }}</el-tag>
        </div>
      </div>
      <template #footer>
        <el-button @click="showConfigDialog = false">取消</el-button>
        <el-button type="primary" @click="submitCustomTask" class="!bg-[#1a1a2e]">创建并启动</el-button>
      </template>
    </el-dialog>
  </div>
</template>