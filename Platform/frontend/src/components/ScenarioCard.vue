<script setup lang="ts">
import { computed } from 'vue'
import type { Scenario } from '../types'

const props = defineProps<{
  scenario: Scenario
  selected?: boolean
}>()

const emit = defineEmits<{
  (e: 'click'): void
}>()

const nodeCount = computed(() => props.scenario.pipeline.nodes.length)
</script>

<template>
  <div
    @click="emit('click')"
    :class="[
      'group relative rounded-2xl p-5 cursor-pointer transition-all duration-300 border-2 overflow-hidden',
      selected ? 'border-current shadow-lg scale-[1.02]' : 'border-transparent hover:border-gray-200 hover:shadow-md hover:scale-[1.01]',
    ]"
    :style="{ borderColor: selected ? scenario.color : undefined }"
  >
    <div class="absolute inset-0 opacity-5 group-hover:opacity-10 transition-opacity" :style="{ background: `linear-gradient(135deg, ${scenario.color}, transparent)` }" />
    <div class="relative">
      <div class="flex items-center gap-3 mb-3">
        <span class="text-2xl">{{ scenario.icon }}</span>
        <h3 class="text-sm font-bold text-gray-800">{{ scenario.name }}</h3>
      </div>
      <p class="text-xs text-gray-500 mb-4 leading-relaxed">{{ scenario.description }}</p>
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-1.5">
          <span class="w-2 h-2 rounded-full" :style="{ backgroundColor: scenario.color }" />
          <span class="text-xs text-gray-400">{{ scenario.category }}</span>
        </div>
        <div v-if="scenario.pipeline.custom" class="text-xs text-purple-500 font-medium">自定义编排</div>
        <div v-else class="text-xs text-gray-400">{{ nodeCount }} 个节点</div>
      </div>
      <div v-if="!scenario.pipeline.custom" class="flex gap-1 mt-3">
        <div v-for="node in scenario.pipeline.nodes.slice(0, 6)" :key="node.id"
          :class="[
            'w-6 h-6 rounded flex items-center justify-center text-xs',
            node.is_loop ? 'bg-purple-100 text-purple-600' : 'bg-gray-100 text-gray-500',
          ]"
          :title="node.name"
        >
          {{ node.is_loop ? '↻' : '⚡' }}
        </div>
        <div v-if="nodeCount > 6" class="text-xs text-gray-300 ml-1">+{{ nodeCount - 6 }}</div>
      </div>
    </div>
  </div>
</template>