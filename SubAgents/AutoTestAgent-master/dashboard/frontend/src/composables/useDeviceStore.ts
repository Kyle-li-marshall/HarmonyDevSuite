import { reactive, computed } from 'vue'
import { listDevices, selectDevice as apiSelectDevice } from '@/api'
import type { DeviceInfo } from '@/types'

const state = reactive({
  devices: [] as DeviceInfo[],
  hdcAvailable: false,
  hdcDetail: '',
  loading: false,
})

const currentDevice = computed(() => state.devices.find(d => d.is_current) ?? null)

async function fetchDevices() {
  state.loading = true
  try {
    const res = await listDevices()
    state.devices = res.devices
    state.hdcAvailable = res.hdc_available
    state.hdcDetail = res.hdc_detail || ''
  } finally {
    state.loading = false
  }
}

async function selectDevice(sn: string) {
  await apiSelectDevice(sn)
  await fetchDevices()
}

export function useDeviceStore() {
  return {
    get devices() { return state.devices },
    set devices(v) { state.devices = v },
    get hdcAvailable() { return state.hdcAvailable },
    set hdcAvailable(v) { state.hdcAvailable = v },
    get hdcDetail() { return state.hdcDetail },
    set hdcDetail(v) { state.hdcDetail = v },
    get loading() { return state.loading },
    set loading(v) { state.loading = v },

    get currentDevice() { return currentDevice.value },

    fetchDevices,
    selectDevice,
  }
}
