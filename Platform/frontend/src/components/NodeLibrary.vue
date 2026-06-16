<script setup lang="ts">
import { computed, ref } from 'vue'
import type { CustomNodeTemplate } from '../types'

const props = defineProps<{
  templates: CustomNodeTemplate[]
  availableSkills: string[]
  availableSubagents: string[]
}>()

const emit = defineEmits<{
  (e: 'add', template: CustomNodeTemplate): void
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

function nodeBadgeColor(t: CustomNodeTemplate): string {
  if (t.is_loop) return 'var(--accent-purple)'
  if (t.subagent_type) return 'var(--accent-orange)'
  return 'var(--accent-blue)'
}
</script>

<template>
  <div class="h-full flex flex-col">
    <h3 class="text-[13px] font-semibold text-[var(--text-primary)] mb-3">Node Library</h3>
    <input v-model="searchQuery" placeholder="Search nodes..."
      class="w-full px-3 py-2 text-[12px] border border-[var(--border-card)] rounded-lg mb-3 focus:border-[var(--accent-blue)] focus:outline-none bg-white transition-colors" />
    <div class="flex-1 overflow-auto space-y-1.5">
      <div v-for="template in filteredTemplates" :key="template.id"
        @click="emit('add', template)"
        class="flex items-center gap-2.5 px-3 py-2.5 rounded-lg cursor-pointer hover:bg-[var(--bg-page)] transition-all group">
        <div :style="{ backgroundColor: nodeBadgeColor(template) }"
          class="w-6 h-6 rounded-md flex items-center justify-center text-white text-[10px] font-bold shrink-0">
          {{ template.is_loop ? '↻' : template.subagent_type ? '🤖' : '⚡' }}
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-[12px] font-medium text-[var(--text-primary)] truncate">{{ template.name }}</div>
          <div class="text-[11px] text-[var(--text-muted)] truncate">{{ template.description }}</div>
        </div>
        <span class="text-[11px] text-[var(--accent-blue)] opacity-0 group-hover:opacity-100 transition-opacity font-medium">+ Add</span>
      </div>
    </div>
    <div class="mt-3 pt-3 border-t border-[var(--border-subtle)]">
      <p class="text-[11px] text-[var(--text-muted)]">Skills: {{ availableSkills.length }} | SubAgents: {{ availableSubagents.length }}</p>
    </div>
  </div>
</template>