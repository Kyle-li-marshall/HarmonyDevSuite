<script setup lang="ts">
import { computed, ref } from 'vue'
import type { PipelineNode } from '../types'

const props = defineProps<{
  templates: PipelineNode[]
  availableSkills: string[]
  availableSubagents: string[]
}>()

const emit = defineEmits<{
  (e: 'add', template: PipelineNode): void
}>()

const searchQuery = ref('')

const filteredTemplates = computed(() => {
  if (!searchQuery.value) return props.templates
  const q = searchQuery.value.toLowerCase()
  return props.templates.filter(t =>
    t.name.toLowerCase().includes(q) ||
    t.description.toLowerCase().includes(q) ||
    (t.skill && t.skill.toLowerCase().includes(q))
  )
})
</script>

<template>
  <div class="h-full flex flex-col">
    <h3 class="text-sm font-semibold text-gray-700 mb-2 px-1">节点库</h3>
    <input
      v-model="searchQuery"
      placeholder="搜索节点..."
      class="w-full px-3 py-1.5 text-xs border border-gray-200 rounded-md mb-2 focus:border-blue-400 focus:outline-none"
    />
    <div class="flex-1 overflow-auto space-y-1">
      <div v-for="template in filteredTemplates" :key="template.id"
        @click="emit('add', template)"
        class="flex items-center gap-2 px-2 py-2 rounded-md cursor-pointer hover:bg-gray-100 transition-colors group border border-transparent hover:border-blue-200"
      >
        <div :class="[
          'w-6 h-6 rounded flex items-center justify-center text-xs font-bold text-white',
          template.is_loop ? 'bg-purple-500' : template.subagent_type ? 'bg-orange-500' : 'bg-[#1a1a2e]',
        ]">
          {{ template.is_loop ? '↻' : template.subagent_type ? '🤖' : '⚡' }}
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-xs font-medium text-gray-700 truncate">{{ template.name }}</div>
          <div class="text-xs text-gray-400 truncate">{{ template.description }}</div>
        </div>
        <span class="text-xs text-blue-400 opacity-0 group-hover:opacity-100 transition-opacity">+ 添加</span>
      </div>
    </div>
    <div class="mt-2 pt-2 border-t border-gray-100">
      <p class="text-xs text-gray-400">Skills: {{ availableSkills.length }} | SubAgents: {{ availableSubagents.length }}</p>
    </div>
  </div>
</template>