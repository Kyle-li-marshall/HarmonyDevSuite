import { reactive } from 'vue'
import { getConfig, getLocalConfig, updateLocalConfig as apiUpdateLocalConfig } from '@/api'
import type { AppConfig, LocalConfig } from '@/types'

const state = reactive({
  effectiveConfig: null as AppConfig | null,
  localConfig: null as LocalConfig | null,
  loading: false,
})

async function fetchConfig() {
  state.loading = true
  try {
    const [effective, local] = await Promise.all([getConfig(), getLocalConfig()])
    state.effectiveConfig = effective
    state.localConfig = local
  } finally {
    state.loading = false
  }
}

async function updateLocalConfig(data: LocalConfig): Promise<AppConfig> {
  const result = await apiUpdateLocalConfig(data)
  state.effectiveConfig = result
  const local = await getLocalConfig()
  state.localConfig = local
  return result
}

export function useConfigStore() {
  return {
    get effectiveConfig() { return state.effectiveConfig },
    set effectiveConfig(v) { state.effectiveConfig = v },
    get localConfig() { return state.localConfig },
    set localConfig(v) { state.localConfig = v },
    get loading() { return state.loading },
    set loading(v) { state.loading = v },

    fetchConfig,
    updateLocalConfig,
  }
}
