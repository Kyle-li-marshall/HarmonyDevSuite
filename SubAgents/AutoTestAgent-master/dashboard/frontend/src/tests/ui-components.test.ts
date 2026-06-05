import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import {
  UiButton, UiTag, UiInput, UiInputNumber, UiSelect,
  UiCheckbox, UiModal, UiProgress, UiPagination, UiImageViewer
} from '@/ui/components'

describe('UiButton', () => {
  it('should render slot content', () => {
    const wrapper = mount(UiButton, { slots: { default: 'Click Me' } })
    expect(wrapper.text()).toBe('Click Me')
  })

  it('should apply type class', () => {
    const wrapper = mount(UiButton, { props: { type: 'primary' } })
    expect(wrapper.classes()).toContain('ui-btn-primary')
  })

  it('should apply size class', () => {
    const wrapper = mount(UiButton, { props: { size: 'small' } })
    expect(wrapper.classes()).toContain('ui-btn-small')
  })

  it('should be disabled when disabled prop is true', () => {
    const wrapper = mount(UiButton, { props: { disabled: true } })
    expect(wrapper.attributes('disabled')).toBeDefined()
    expect(wrapper.classes()).toContain('ui-btn-disabled')
  })

  it('should be disabled when loading', () => {
    const wrapper = mount(UiButton, { props: { loading: true } })
    expect(wrapper.attributes('disabled')).toBeDefined()
    expect(wrapper.classes()).toContain('ui-btn-loading')
  })

  it('should show spinner when loading', () => {
    const wrapper = mount(UiButton, { props: { loading: true } })
    expect(wrapper.find('.ui-btn-spinner').exists()).toBe(true)
  })

  it('should not show spinner when not loading', () => {
    const wrapper = mount(UiButton, { props: { loading: false } })
    expect(wrapper.find('.ui-btn-spinner').exists()).toBe(false)
  })

  it('should emit click event', async () => {
    const wrapper = mount(UiButton)
    await wrapper.trigger('click')
    expect(wrapper.emitted('click')).toHaveLength(1)
  })

  it('should not emit click when disabled', async () => {
    const wrapper = mount(UiButton, { props: { disabled: true } })
    await wrapper.trigger('click')
    expect(wrapper.emitted('click')).toBeUndefined()
  })

  it('should not emit click when loading', async () => {
    const wrapper = mount(UiButton, { props: { loading: true } })
    await wrapper.trigger('click')
    expect(wrapper.emitted('click')).toBeUndefined()
  })

  it('should apply text class when text prop is true', () => {
    const wrapper = mount(UiButton, { props: { text: true } })
    expect(wrapper.classes()).toContain('ui-btn-text')
  })
})

describe('UiTag', () => {
  it('should render slot content', () => {
    const wrapper = mount(UiTag, { slots: { default: 'PASS' } })
    expect(wrapper.text()).toBe('PASS')
  })

  it('should apply type class', () => {
    const wrapper = mount(UiTag, { props: { type: 'success' } })
    expect(wrapper.classes()).toContain('ui-tag-success')
  })

  it('should apply size class', () => {
    const wrapper = mount(UiTag, { props: { size: 'small' } })
    expect(wrapper.classes()).toContain('ui-tag-small')
  })

  it('should apply effect class', () => {
    const wrapper = mount(UiTag, { props: { effect: 'dark' } })
    expect(wrapper.classes()).toContain('ui-tag-dark')
  })

  it('should default to info type and light effect', () => {
    const wrapper = mount(UiTag)
    expect(wrapper.classes()).toContain('ui-tag-info')
    expect(wrapper.classes()).toContain('ui-tag-light')
  })
})

describe('UiInput', () => {
  it('should render input element', () => {
    const wrapper = mount(UiInput)
    expect(wrapper.find('input.ui-input').exists()).toBe(true)
  })

  it('should bind modelValue', () => {
    const wrapper = mount(UiInput, { props: { modelValue: 'hello' } })
    expect((wrapper.find('input').element as HTMLInputElement).value).toBe('hello')
  })

  it('should emit update:modelValue on input', async () => {
    const wrapper = mount(UiInput, { props: { modelValue: '' } })
    const input = wrapper.find('input')
    await input.setValue('new value')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual(['new value'])
  })

  it('should render textarea when type is textarea', () => {
    const wrapper = mount(UiInput, { props: { type: 'textarea' } })
    expect(wrapper.find('textarea').exists()).toBe(true)
    expect(wrapper.find('input').exists()).toBe(false)
  })

  it('should set textarea rows', () => {
    const wrapper = mount(UiInput, { props: { type: 'textarea', rows: 5 } })
    expect(wrapper.find('textarea').attributes('rows')).toBe('5')
  })

  it('should apply placeholder', () => {
    const wrapper = mount(UiInput, { props: { placeholder: 'Enter text' } })
    expect(wrapper.find('input').attributes('placeholder')).toBe('Enter text')
  })

  it('should be readonly when prop set', () => {
    const wrapper = mount(UiInput, { props: { readonly: true } })
    expect(wrapper.find('input').attributes('readonly')).toBeDefined()
  })

  it('should be disabled when prop set', () => {
    const wrapper = mount(UiInput, { props: { disabled: true } })
    expect(wrapper.find('input').attributes('disabled')).toBeDefined()
  })

  it('should show clear button when clearable and has value', () => {
    const wrapper = mount(UiInput, { props: { clearable: true, modelValue: 'text' } })
    expect(wrapper.find('.ui-input-clear').exists()).toBe(true)
  })

  it('should not show clear button when value is empty', () => {
    const wrapper = mount(UiInput, { props: { clearable: true, modelValue: '' } })
    expect(wrapper.find('.ui-input-clear').exists()).toBe(false)
  })

  it('should emit empty string when clear button clicked', async () => {
    const wrapper = mount(UiInput, { props: { clearable: true, modelValue: 'text' } })
    await wrapper.find('.ui-input-clear').trigger('click')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([''])
  })
})

describe('UiInputNumber', () => {
  it('should render number input', () => {
    const wrapper = mount(UiInputNumber)
    expect(wrapper.find('input[type="number"]').exists()).toBe(true)
  })

  it('should bind modelValue', () => {
    const wrapper = mount(UiInputNumber, { props: { modelValue: 42 } })
    expect((wrapper.find('input').element as HTMLInputElement).value).toBe('42')
  })

  it('should emit number on input', async () => {
    const wrapper = mount(UiInputNumber, { props: { modelValue: 0 } })
    const input = wrapper.find('input')
    await input.setValue('100')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([100])
  })

  it('should emit undefined when input is cleared', async () => {
    const wrapper = mount(UiInputNumber, { props: { modelValue: 5 } })
    const input = wrapper.find('input')
    await input.setValue('')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([undefined])
  })

  it('should apply min attribute', () => {
    const wrapper = mount(UiInputNumber, { props: { min: 10 } })
    expect(wrapper.find('input').attributes('min')).toBe('10')
  })
})

describe('UiSelect', () => {
  const options = [
    { label: 'Option A', value: 'a' },
    { label: 'Option B', value: 'b' },
    { label: 'Option C', value: 'c' },
  ]

  it('should render trigger', () => {
    const wrapper = mount(UiSelect, { props: { options } })
    expect(wrapper.find('.ui-select-trigger').exists()).toBe(true)
  })

  it('should show placeholder when no value', () => {
    const wrapper = mount(UiSelect, { props: { options, placeholder: 'Select one' } })
    expect(wrapper.find('.ui-select-placeholder').text()).toBe('Select one')
  })

  it('should show selected label', () => {
    const wrapper = mount(UiSelect, { props: { options, modelValue: 'b' } })
    expect(wrapper.find('.ui-select-value').text()).toBe('Option B')
  })

  it('should open dropdown on click', async () => {
    const wrapper = mount(UiSelect, { props: { options } })
    expect(wrapper.find('.ui-select-dropdown').exists()).toBe(false)
    await wrapper.find('.ui-select').trigger('click')
    expect(wrapper.find('.ui-select-dropdown').exists()).toBe(true)
  })

  it('should render all options in dropdown', async () => {
    const wrapper = mount(UiSelect, { props: { options } })
    await wrapper.find('.ui-select').trigger('click')
    expect(wrapper.findAll('.ui-select-option')).toHaveLength(3)
  })

  it('should emit update:modelValue on option click', async () => {
    const wrapper = mount(UiSelect, { props: { options } })
    await wrapper.find('.ui-select').trigger('click')
    await wrapper.findAll('.ui-select-option')[1].trigger('click')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual(['b'])
    expect(wrapper.emitted('change')?.[0]).toEqual(['b'])
  })

  it('should mark active option', async () => {
    const wrapper = mount(UiSelect, { props: { options, modelValue: 'a' } })
    await wrapper.find('.ui-select').trigger('click')
    expect(wrapper.findAll('.ui-select-option')[0].classes()).toContain('ui-select-option-active')
  })

  it('should show clear button when clearable and has value', () => {
    const wrapper = mount(UiSelect, { props: { options, modelValue: 'a', clearable: true } })
    expect(wrapper.find('.ui-select-clear').exists()).toBe(true)
  })

  it('should emit empty on clear', async () => {
    const wrapper = mount(UiSelect, { props: { options, modelValue: 'a', clearable: true } })
    await wrapper.find('.ui-select-clear').trigger('click')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([''])
  })
})

describe('UiCheckbox', () => {
  it('should render unchecked by default', () => {
    const wrapper = mount(UiCheckbox, { props: { modelValue: false } })
    expect(wrapper.classes()).not.toContain('ui-checkbox-checked')
  })

  it('should render checked when modelValue is true', () => {
    const wrapper = mount(UiCheckbox, { props: { modelValue: true } })
    expect(wrapper.classes()).toContain('ui-checkbox-checked')
  })

  it('should toggle on click', async () => {
    const wrapper = mount(UiCheckbox, { props: { modelValue: false } })
    await wrapper.trigger('click')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([true])
    expect(wrapper.emitted('change')?.[0]).toEqual([true])
  })

  it('should toggle from true to false', async () => {
    const wrapper = mount(UiCheckbox, { props: { modelValue: true } })
    await wrapper.trigger('click')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([false])
  })

  it('should show check icon when checked', () => {
    const wrapper = mount(UiCheckbox, { props: { modelValue: true } })
    expect(wrapper.find('svg').exists()).toBe(true)
  })

  it('should show indeterminate style', () => {
    const wrapper = mount(UiCheckbox, { props: { modelValue: false, indeterminate: true } })
    expect(wrapper.classes()).toContain('ui-checkbox-indeterminate')
  })
})

describe('UiModal', () => {
  it('should not render when modelValue is false', () => {
    const wrapper = mount(UiModal, { props: { modelValue: false } })
    expect(wrapper.find('.ui-modal-mask').exists()).toBe(false)
  })

  it('should render when modelValue is true', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true, title: 'Test Modal' },
      slots: { default: '<p>Content</p>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal').exists()).toBe(true)
    expect(wrapper.find('.ui-modal-title').text()).toBe('Test Modal')
  })

  it('should emit close when close button clicked', async () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true },
      global: { stubs: { teleport: true } },
    })
    await wrapper.find('.ui-modal-close').trigger('click')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([false])
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('should close on mask click when closeOnClickModal is true', async () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true, closeOnClickModal: true },
      global: { stubs: { teleport: true } },
    })
    await wrapper.find('.ui-modal-mask').trigger('click')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([false])
  })

  it('should not close on mask click when closeOnClickModal is false', async () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true, closeOnClickModal: false },
      global: { stubs: { teleport: true } },
    })
    await wrapper.find('.ui-modal-mask').trigger('click')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
  })

  it('should render footer slot', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true },
      slots: { default: 'Body', footer: '<button>OK</button>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal-footer').exists()).toBe(true)
  })

  it('should apply custom width', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true, width: 800 },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal').attributes('style')).toContain('width: 800px')
  })
})

describe('UiProgress', () => {
  it('should render progress bar', () => {
    const wrapper = mount(UiProgress, { props: { percentage: 50 } })
    expect(wrapper.find('.ui-progress').exists()).toBe(true)
    expect(wrapper.find('.ui-progress-inner').attributes('style')).toContain('width: 50%')
  })

  it('should handle 0%', () => {
    const wrapper = mount(UiProgress, { props: { percentage: 0 } })
    expect(wrapper.find('.ui-progress-inner').attributes('style')).toContain('width: 0%')
  })

  it('should handle 100%', () => {
    const wrapper = mount(UiProgress, { props: { percentage: 100 } })
    expect(wrapper.find('.ui-progress-inner').attributes('style')).toContain('width: 100%')
  })

  it('should apply custom strokeWidth', () => {
    const wrapper = mount(UiProgress, { props: { percentage: 50, strokeWidth: 10 } })
    expect(wrapper.find('.ui-progress-bar').attributes('style')).toContain('height: 10px')
  })
})

describe('UiPagination', () => {
  it('should not render when total pages <= 1', () => {
    const wrapper = mount(UiPagination, { props: { total: 10, pageSize: 20 } })
    expect(wrapper.find('.ui-pagination').exists()).toBe(false)
  })

  it('should render when total pages > 1', () => {
    const wrapper = mount(UiPagination, { props: { total: 50, pageSize: 20, currentPage: 1 } })
    expect(wrapper.find('.ui-pagination').exists()).toBe(true)
  })

  it('should show correct page count', () => {
    const wrapper = mount(UiPagination, { props: { total: 100, pageSize: 20, currentPage: 1 } })
    const buttons = wrapper.findAll('.ui-pagination-btn')
    expect(buttons.length).toBeGreaterThanOrEqual(5)
  })

  it('should disable prev button on first page', () => {
    const wrapper = mount(UiPagination, { props: { total: 100, pageSize: 20, currentPage: 1 } })
    const prevBtn = wrapper.findAll('.ui-pagination-btn')[0]
    expect(prevBtn.attributes('disabled')).toBeDefined()
  })

  it('should disable next button on last page', () => {
    const wrapper = mount(UiPagination, { props: { total: 100, pageSize: 20, currentPage: 5 } })
    const buttons = wrapper.findAll('.ui-pagination-btn')
    const nextBtn = buttons[buttons.length - 1]
    expect(nextBtn.attributes('disabled')).toBeDefined()
  })

  it('should emit page change on click', async () => {
    const wrapper = mount(UiPagination, { props: { total: 100, pageSize: 20, currentPage: 1 } })
    const buttons = wrapper.findAll('.ui-pagination-btn')
    await buttons[2].trigger('click')
    expect(wrapper.emitted('update:currentPage')).toBeTruthy()
  })

  it('should show total info', () => {
    const wrapper = mount(UiPagination, { props: { total: 100, pageSize: 20, currentPage: 1 } })
    expect(wrapper.find('.ui-pagination-info').text()).toBe('100 条')
  })

  it('should show ellipsis for many pages', () => {
    const wrapper = mount(UiPagination, { props: { total: 200, pageSize: 10, currentPage: 10 } })
    expect(wrapper.findAll('.ui-pagination-ellipsis').length).toBeGreaterThanOrEqual(1)
  })

  it('should mark current page as active', () => {
    const wrapper = mount(UiPagination, { props: { total: 100, pageSize: 20, currentPage: 3 } })
    expect(wrapper.find('.ui-pagination-btn.active').exists()).toBe(true)
  })
})

describe('UiImageViewer', () => {
  it('should not render when urlList is empty', () => {
    const wrapper = mount(UiImageViewer, {
      props: { urlList: [] },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-image-viewer').exists()).toBe(false)
  })

  it('should render images when urlList has items', () => {
    const wrapper = mount(UiImageViewer, {
      props: { urlList: ['/img1.png', '/img2.png'] },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.findAll('.ui-image-viewer-img')).toHaveLength(2)
  })

  it('should emit close on backdrop click', async () => {
    const wrapper = mount(UiImageViewer, {
      props: { urlList: ['/img1.png'] },
      global: { stubs: { teleport: true } },
    })
    await wrapper.find('.ui-image-viewer').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('should not emit close when clicking image', async () => {
    const wrapper = mount(UiImageViewer, {
      props: { urlList: ['/img1.png'] },
      global: { stubs: { teleport: true } },
    })
    await wrapper.find('.ui-image-viewer-img').trigger('click')
    expect(wrapper.emitted('close')).toBeUndefined()
  })
})
