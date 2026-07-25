import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { describe, expect, it } from 'vitest'

import DeviceSelectorInput from '../src/components/DeviceSelectorInput.vue'
import en from '../src/locales/en'


const i18n = createI18n({
  legacy: false,
  locale: 'en',
  messages: { en },
})

const devices = [
  {
    device_sn: 'phone-1',
    model: 'Phone',
    status: 'online',
    is_emulator: false,
  },
  {
    device_sn: 'emulator-1',
    model: 'Emulator',
    status: 'offline',
    is_emulator: true,
  },
]

describe('DeviceSelectorInput', () => {
  it('keeps emulator support behind the registered special component', () => {
    const wrapper = mount(DeviceSelectorInput, {
      props: {
        modelValue: '',
        devices,
        mode: 'all',
      },
      global: { plugins: [i18n] },
    })

    expect(wrapper.attributes('data-real-count')).toBe('1')
    expect(wrapper.attributes('data-emulator-count')).toBe('1')
  })

  it('filters emulators for real-device-only workflows and refreshes', async () => {
    const wrapper = mount(DeviceSelectorInput, {
      props: {
        modelValue: '',
        devices,
        mode: 'real-only',
      },
      global: { plugins: [i18n] },
    })

    expect(wrapper.attributes('data-real-count')).toBe('1')
    expect(wrapper.attributes('data-emulator-count')).toBe('0')
    await wrapper.get('[aria-label="refresh devices"]').trigger('click')
    expect(wrapper.emitted('refresh')).toHaveLength(1)
  })
})
