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

describe('DeviceSelectorInput multiple mode', () => {
  const multiDevices = [
    {
      device_sn: 'phone-1',
      model: 'Phone',
      status: 'online',
      is_emulator: false,
    },
    {
      device_sn: 'phone-2',
      model: 'Phone',
      status: 'online',
      is_emulator: false,
    },
  ]

  it('enables multiple selection on the underlying select', () => {
    const wrapper = mount(DeviceSelectorInput, {
      props: {
        modelValue: [],
        devices: multiDevices,
        mode: 'real-only',
        multiple: true,
      },
      global: { plugins: [i18n] },
    })

    const select = wrapper.findComponent({ name: 'ElSelect' })
    expect(select.props('multiple')).toBe(true)
  })

  it('emits an array value in multiple mode', async () => {
    const wrapper = mount(DeviceSelectorInput, {
      props: {
        modelValue: [],
        devices: multiDevices,
        mode: 'real-only',
        multiple: true,
      },
      global: { plugins: [i18n] },
    })

    const select = wrapper.findComponent({ name: 'ElSelect' })
    await select.vm.$emit('update:modelValue', ['phone-1', 'phone-2'])
    const emitted = wrapper.emitted('update:modelValue')
    expect(emitted).toBeTruthy()
    expect(emitted![0]).toEqual([['phone-1', 'phone-2']])
  })

  it('normalizes a non-array value to an empty array in multiple mode', async () => {
    const wrapper = mount(DeviceSelectorInput, {
      props: {
        modelValue: [],
        devices: multiDevices,
        mode: 'real-only',
        multiple: true,
      },
      global: { plugins: [i18n] },
    })

    const select = wrapper.findComponent({ name: 'ElSelect' })
    await select.vm.$emit('update:modelValue', undefined)
    const emitted = wrapper.emitted('update:modelValue')
    expect(emitted![0]).toEqual([[]])
  })

  it('still emits a string value in single mode', async () => {
    const wrapper = mount(DeviceSelectorInput, {
      props: {
        modelValue: '',
        devices: multiDevices,
        mode: 'real-only',
      },
      global: { plugins: [i18n] },
    })

    const select = wrapper.findComponent({ name: 'ElSelect' })
    expect(select.props('multiple')).toBe(false)
    await select.vm.$emit('update:modelValue', 'phone-1')
    const emitted = wrapper.emitted('update:modelValue')
    expect(emitted![0]).toEqual(['phone-1'])
  })

  it('shows the multi-device hint when several real devices are connected', () => {
    const wrapper = mount(DeviceSelectorInput, {
      props: {
        modelValue: [],
        devices: multiDevices,
        mode: 'real-only',
        multiple: true,
      },
      global: { plugins: [i18n] },
    })

    const hint = wrapper.find('.device-hint')
    expect(hint.exists()).toBe(true)
    expect(hint.text()).toContain('device-per-role')
  })

  it('hides the multi-device hint in single mode', () => {
    const wrapper = mount(DeviceSelectorInput, {
      props: {
        modelValue: '',
        devices: multiDevices,
        mode: 'real-only',
      },
      global: { plugins: [i18n] },
    })

    expect(wrapper.find('.device-hint').exists()).toBe(false)
  })
})
