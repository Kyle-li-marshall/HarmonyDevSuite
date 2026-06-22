<script setup lang="ts">
import { ref, watch, onMounted, computed } from 'vue'
import { getTaskArtifact } from '../api'

const props = defineProps<{
  taskId: string
}>()

interface FeatureItem {
  id: string
  name: string
  description: string
  sourcePath: string
  risk: string
  entry: string
  level: number
  parentId: string
}

interface TestIntent {
  id: string
  name: string
  featureRef: string
  priority: string
  description: string
  precondition: string
  steps: string[]
  expectedResult: string
}

const activeTab = ref<'feature' | 'test'>('feature')
const featureItems = ref<FeatureItem[]>([])
const testIntents = ref<TestIntent[]>([])
const projectInfo = ref<Record<string, any>>({})
const testInfo = ref<Record<string, any>>({})
const loading = ref(false)
const loaded = ref(false)
const error = ref('')

const priorityColors: Record<string, string> = {
  'P0': 'bg-red-100 text-red-700 border-red-300',
  'P0-关键': 'bg-red-100 text-red-700 border-red-300',
  'P1': 'bg-orange-100 text-orange-700 border-orange-300',
  'P1-重要': 'bg-orange-100 text-orange-700 border-orange-300',
  'P2': 'bg-blue-100 text-blue-700 border-blue-300',
  'P2-一般': 'bg-blue-100 text-blue-700 border-blue-300',
  'P3': 'bg-gray-100 text-gray-700 border-gray-300',
  'P3-次要': 'bg-gray-100 text-gray-700 border-gray-300',
}

function getPriorityClass(priority: string): string {
  for (const key of Object.keys(priorityColors)) {
    if (priority.includes(key)) return priorityColors[key]
  }
  return 'bg-gray-100 text-gray-600 border-gray-300'
}

function getRiskClass(risk: string): string {
  if (risk.includes('高')) return 'bg-red-50 text-red-600'
  if (risk.includes('中')) return 'bg-orange-50 text-orange-600'
  if (risk.includes('低')) return 'bg-green-50 text-green-600'
  return ''
}

function flattenFeatureTree(tree: Record<string, any>, parentId = '', level = 1): FeatureItem[] {
  const items: FeatureItem[] = []
  if (!tree || typeof tree !== 'object') return items

  for (const [key, val] of Object.entries(tree)) {
    if (val && typeof val === 'object') {
      const name = val['功能名称'] || key
      const desc = val['功能描述'] || ''
      const src = val['源码路径'] || ''
      const risk = val['迁移风险'] || ''
      const entry = val['入口'] || ''

      items.push({
        id: key,
        name,
        description: desc,
        sourcePath: src,
        risk,
        entry,
        level,
        parentId,
      })

      const subKey = '子功能'
      if (val[subKey] && typeof val[subKey] === 'object') {
        items.push(...flattenFeatureTree(val[subKey], key, level + 1))
      }
    }
  }
  return items
}

// Group features by level
const featuresByLevel = computed(() => {
  const groups: Record<number, FeatureItem[]> = {}
  for (const item of featureItems.value) {
    if (!groups[item.level]) groups[item.level] = []
    groups[item.level].push(item)
  }
  return groups
})

const maxLevel = computed(() => {
  return Math.max(...Object.keys(featuresByLevel.value).map(Number), 1)
})

async function loadArtifacts() {
  if (loaded.value || loading.value) return
  loading.value = true
  error.value = ''

  try {
    const [featRes, testRes] = await Promise.allSettled([
      getTaskArtifact(props.taskId, 'feature_tree'),
      getTaskArtifact(props.taskId, 'test_intents'),
    ])

    if (featRes.status === 'fulfilled') {
      const featData = featRes.value.data.data
      projectInfo.value = featData
      const tree = featData['功能树'] || {}
      featureItems.value = flattenFeatureTree(tree)
    }

    if (testRes.status === 'fulfilled') {
      const testData = testRes.value.data.data
      testInfo.value = testData
      const intents = testData['测试意图'] || []
      testIntents.value = intents.map((item: any) => ({
        id: item['意图编号'] || '',
        name: item['意图名称'] || '',
        featureRef: item['功能引用'] || '',
        priority: item['优先级'] || '',
        description: item['意图描述'] || '',
        precondition: item['前置条件'] || '',
        steps: item['测试步骤'] || [],
        expectedResult: item['预期结果'] || '',
      }))
    }

    loaded.value = true
  } catch (e: any) {
    error.value = e?.response?.data?.detail || 'Failed to load artifacts'
  } finally {
    loading.value = false
  }
}

const hasFeatureTree = computed(() => featureItems.value.length > 0)
const hasTestIntents = computed(() => testIntents.value.length > 0)
const hasAnyArtifact = computed(() => hasFeatureTree.value || hasTestIntents.value)

watch(() => props.taskId, () => {
  loaded.value = false
  featureItems.value = []
  testIntents.value = []
})

defineExpose({ loadArtifacts })

onMounted(() => {
  loadArtifacts()
})
</script>

<template>
  <div v-if="loading" class="p-4 text-center text-gray-400 text-sm">
    Loading artifacts...
  </div>
  <div v-else-if="!hasAnyArtifact && loaded" class="p-4 text-center text-gray-400 text-sm">
    Artifacts not generated yet
  </div>
  <div v-else-if="error" class="p-4 text-center text-red-400 text-sm">
    {{ error }}
  </div>
  <div v-else class="flex flex-col h-full">
    <!-- Tab bar -->
    <div class="flex border-b border-gray-200 bg-gray-50">
      <button
        v-if="hasFeatureTree"
        class="px-4 py-2 text-sm font-medium transition-colors border-b-2"
        :class="activeTab === 'feature'
          ? 'text-blue-600 border-blue-600 bg-white'
          : 'text-gray-500 border-transparent hover:text-gray-700 hover:bg-gray-100'"
        @click="activeTab = 'feature'"
      >
        功能清单 ({{ featureItems.length }})
      </button>
      <button
        v-if="hasTestIntents"
        class="px-4 py-2 text-sm font-medium transition-colors border-b-2"
        :class="activeTab === 'test'
          ? 'text-blue-600 border-blue-600 bg-white'
          : 'text-gray-500 border-transparent hover:text-gray-700 hover:bg-gray-100'"
        @click="activeTab = 'test'"
      >
        测试用例清单 ({{ testIntents.length }})
      </button>
    </div>

    <!-- Project info bar -->
    <div v-if="activeTab === 'feature' && projectInfo['项目名称']" class="px-4 py-2 bg-blue-50 text-xs text-gray-600 border-b border-gray-200">
      <span class="font-medium">{{ projectInfo['项目名称'] }}</span>
      <span v-if="projectInfo['项目描述']" class="ml-3 text-gray-500">{{ projectInfo['项目描述'] }}</span>
    </div>
    <div v-if="activeTab === 'test' && testInfo['项目名称']" class="px-4 py-2 bg-blue-50 text-xs text-gray-600 border-b border-gray-200">
      <span class="font-medium">{{ testInfo['项目名称'] }}</span>
      <span v-if="testInfo['测试意图总数']" class="ml-3 text-gray-500">共 {{ testInfo['测试意图总数'] }} 条测试意图</span>
    </div>

    <!-- Feature tree: grouped by level -->
    <div v-show="activeTab === 'feature' && hasFeatureTree" class="flex-1 overflow-auto">
      <div v-for="level in maxLevel" :key="level" class="mb-1">
        <!-- Level header -->
        <div class="sticky top-0 z-20 px-4 py-2 bg-gray-200 text-gray-700 text-sm font-semibold border-b border-gray-300">
          L{{ level }} 功能列表 ({{ featuresByLevel[level]?.length || 0 }})
        </div>
        <!-- Level table -->
        <table class="w-full text-sm">
          <thead class="sticky top-[37px] z-10 bg-gray-100">
            <tr class="text-left text-gray-600 border-b border-gray-200">
              <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 120px">功能编号</th>
              <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 120px">功能名称</th>
              <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 250px">功能描述</th>
              <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 180px">源码路径</th>
              <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 80px">迁移风险</th>
              <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 150px">入口</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(item, idx) in (featuresByLevel[level] || [])"
              :key="item.id + idx"
              class="border-b border-gray-100 hover:bg-blue-50/50 transition-colors"
            >
              <td class="px-3 py-2 text-left font-mono text-xs text-gray-500">{{ item.id }}</td>
              <td class="px-3 py-2 text-left font-medium text-gray-800">{{ item.name }}</td>
              <td class="px-3 py-2 text-left text-gray-600 text-xs leading-relaxed">{{ item.description }}</td>
              <td class="px-3 py-2 text-left font-mono text-xs text-gray-400">{{ item.sourcePath }}</td>
              <td class="px-3 py-2 text-left">
                <span v-if="item.risk" class="inline-block px-2 py-0.5 rounded text-xs font-medium" :class="getRiskClass(item.risk)">
                  {{ item.risk }}
                </span>
              </td>
              <td class="px-3 py-2 text-left font-mono text-xs text-gray-400">{{ item.entry }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Test intents table -->
    <div v-show="activeTab === 'test' && hasTestIntents" class="flex-1 overflow-auto">
      <table class="w-full text-sm">
        <thead class="sticky top-0 bg-gray-100 z-10">
          <tr class="text-left text-gray-600">
            <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 80px">编号</th>
            <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 120px">意图名称</th>
            <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 100px">功能引用</th>
            <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 80px">优先级</th>
            <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 200px">意图描述</th>
            <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 150px">前置条件</th>
            <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 250px">测试步骤</th>
            <th class="px-3 py-2 font-medium whitespace-nowrap" style="min-width: 200px">预期结果</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="(item, idx) in testIntents"
            :key="item.id + idx"
            class="border-b border-gray-100 hover:bg-blue-50/50 transition-colors align-top"
          >
            <td class="px-3 py-2 text-left font-mono text-xs text-gray-500">{{ item.id }}</td>
            <td class="px-3 py-2 text-left font-medium text-gray-800">{{ item.name }}</td>
            <td class="px-3 py-2 text-left font-mono text-xs text-gray-400">{{ item.featureRef }}</td>
            <td class="px-3 py-2 text-left">
              <span class="inline-block px-2 py-0.5 rounded text-xs font-medium border" :class="getPriorityClass(item.priority)">
                {{ item.priority }}
              </span>
            </td>
            <td class="px-3 py-2 text-left text-gray-600 text-xs leading-relaxed">{{ item.description }}</td>
            <td class="px-3 py-2 text-left text-gray-500 text-xs leading-relaxed">{{ item.precondition }}</td>
            <td class="px-3 py-2 text-left">
              <ol class="list-decimal list-inside text-xs text-gray-600 space-y-0.5">
                <li v-for="(step, si) in item.steps" :key="si" class="leading-relaxed">{{ step }}</li>
              </ol>
            </td>
            <td class="px-3 py-2 text-left text-gray-600 text-xs leading-relaxed">{{ item.expectedResult }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
