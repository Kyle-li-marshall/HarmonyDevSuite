<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Refresh } from '@element-plus/icons-vue'

import type { DeviceInfo } from '../api'


const props = withDefaults(defineProps<{
  modelValue: string | string[]
  devices: DeviceInfo[]
  loading?: boolean
  mode?: 'all' | 'real-only'
  detail?: string
  multiple?: boolean
}>(), {
  loading: false,
  mode: 'all',
  detail: '',
  multiple: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: string | string[]]
  refresh: []
}>()

const { t } = useI18n()
const realDevices = computed(
  () => props.devices.filter(device => !device.is_emulator),
)
const emulators = computed(
  () => props.mode === 'all'
    ? props.devices.filter(device => device.is_emulator)
    : [],
)

function refresh(): void {
  emit('refresh')
}

function onUpdate(value: string | string[] | undefined): void {
  if (props.multiple) {
    emit('update:modelValue', Array.isArray(value) ? value : [])
  } else {
    emit('update:modelValue', String(value ?? ''))
  }
}
</script>

<template>
  <div
    class="device-selector-input"
    data-testid="device-selector"
    :data-real-count="realDevices.length"
    :data-emulator-count="emulators.length"
  >
    <div class="selector-row">
      <el-select
        :model-value="modelValue"
        :placeholder="multiple
          ? t('scenarios.deviceMultiSelectPlaceholder')
          : mode === 'real-only'
            ? t('scenarios.deviceSelectPlaceholderRealOnly')
            : t('scenarios.deviceSelectPlaceholder')"
        :multiple="multiple"
        :collapse-tags="multiple"
        :collapse-tags-tooltip="multiple"
        filterable
        :teleported="false"
        :loading="loading"
        class="selector"
        @update:model-value="onUpdate"
        @visible-change="(visible: boolean) => visible && refresh()"
      >
        <el-option-group
          v-if="realDevices.length"
          :label="t('scenarios.deviceGroupReal')"
        >
          <el-option
            v-for="device in realDevices"
            :key="device.device_sn"
            :label="`${device.model || device.device_sn} (${device.device_sn})`"
            :value="device.device_sn"
          />
        </el-option-group>
        <el-option-group
          v-if="emulators.length"
          :label="t('scenarios.deviceGroupEmulator')"
        >
          <el-option
            v-for="device in emulators"
            :key="device.device_sn"
            :label="`${device.model || device.device_sn}${
              device.status === 'online'
                ? ''
                : ` (${t('scenarios.emulatorOffline')})`
            }`"
            :value="device.device_sn"
          />
        </el-option-group>
      </el-select>
      <el-button
        :icon="Refresh"
        :loading="loading"
        aria-label="refresh devices"
        @click="refresh()"
      />
    </div>
    <p
      v-if="multiple && realDevices.length > 1"
      class="device-hint"
    >{{ t('scenarios.deviceMultiHint') }}</p>
    <p
      v-else-if="!realDevices.length && !emulators.length && detail"
      class="device-hint"
    >{{ detail }}</p>
    <p
      v-else-if="emulators.length"
      class="device-hint"
    >
      {{ t('scenarios.emulatorHint') }}
    </p>
  </div>
</template>

<style scoped>
.device-selector-input,.selector { width:100%; }
.selector-row { display:flex; width:100%; gap:8px; }
.selector { flex:1; }
.device-hint { margin-top:4px; color:var(--text-muted); font-size:12px; }
</style>
