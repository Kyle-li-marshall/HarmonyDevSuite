import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import { UiModal } from '@/ui/components'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const cssPath = resolve(__dirname, '../ui/ui.css')
const cssContent = readFileSync(cssPath, 'utf-8')

function getRule(selector: string): string {
  const regex = new RegExp(`${selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s*\\{([^}]*)\\}`, 's')
  const match = cssContent.match(regex)
  return match ? match[1] : ''
}

describe('UiModal layout CSS', () => {
  describe('.ui-modal', () => {
    const rule = getRule('.ui-modal')

    it('should have display: flex', () => {
      expect(rule).toMatch(/display:\s*flex/)
    })

    it('should have flex-direction: column', () => {
      expect(rule).toMatch(/flex-direction:\s*column/)
    })

    it('should have overflow: hidden', () => {
      expect(rule).toMatch(/overflow:\s*hidden/)
    })

    it('should not have overflow-y: auto', () => {
      expect(rule).not.toMatch(/overflow-y:\s*auto/)
    })
  })

  describe('.ui-modal-body', () => {
    const rule = getRule('.ui-modal-body')

    it('should have flex: 1', () => {
      expect(rule).toMatch(/flex:\s*1/)
    })

    it('should have min-height: 0', () => {
      expect(rule).toMatch(/min-height:\s*0/)
    })

    it('should have overflow-y: auto', () => {
      expect(rule).toMatch(/overflow-y:\s*auto/)
    })
  })
})

describe('UiModal header/footer flex-shrink CSS', () => {
  it('.ui-modal-header should have flex-shrink: 0', () => {
    const rule = getRule('.ui-modal-header')
    expect(rule).toMatch(/flex-shrink:\s*0/)
  })

  it('.ui-modal-footer should have flex-shrink: 0', () => {
    const rule = getRule('.ui-modal-footer')
    expect(rule).toMatch(/flex-shrink:\s*0/)
  })
})

describe('UiModal #header slot', () => {
  it('should render #header slot content', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true },
      slots: { header: '<div class="custom-header">Custom Header</div>', default: '<p>Body</p>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal-header').exists()).toBe(true)
    expect(wrapper.find('.custom-header').exists()).toBe(true)
    expect(wrapper.find('.custom-header').text()).toBe('Custom Header')
  })

  it('should prioritize #header slot over title prop', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true, title: 'Prop Title' },
      slots: { header: '<div class="slot-header">Slot Header</div>', default: '<p>Body</p>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.slot-header').exists()).toBe(true)
    expect(wrapper.find('.ui-modal-title').exists()).toBe(false)
  })

  it('should apply ui-modal-has-title class when #header slot is used without title prop', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true },
      slots: { header: '<div>Header</div>', default: '<p>Body</p>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal').classes()).toContain('ui-modal-has-title')
  })

  it('should apply ui-modal-has-title class when title prop is used without #header slot', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true, title: 'Title' },
      slots: { default: '<p>Body</p>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal').classes()).toContain('ui-modal-has-title')
  })

  it('should render title prop as fallback when no #header slot', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true, title: 'Fallback Title' },
      slots: { default: '<p>Body</p>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal-header').exists()).toBe(true)
    expect(wrapper.find('.ui-modal-title').text()).toBe('Fallback Title')
  })

  it('should not render header when neither title nor #header slot provided', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true },
      slots: { default: '<p>Body</p>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal-header').exists()).toBe(false)
    expect(wrapper.find('.ui-modal').classes()).not.toContain('ui-modal-has-title')
  })
})

describe('UiModal DOM structure', () => {
  it('should render header, close, body, footer as direct children of .ui-modal', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true, title: 'Test' },
      slots: { default: '<p>Body</p>', footer: '<button>OK</button>' },
      global: { stubs: { teleport: true } },
    })
    const modal = wrapper.find('.ui-modal')
    expect(modal.exists()).toBe(true)

    const children = modal.element.children
    const childClasses = Array.from(children).map(el => el.className)
    expect(childClasses).toContain('ui-modal-header')
    expect(childClasses).toContain('ui-modal-close')
    expect(childClasses).toContain('ui-modal-body')
    expect(childClasses).toContain('ui-modal-footer')
  })

  it('should render body between close button and footer', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true, title: 'Test' },
      slots: { default: '<p>Body</p>', footer: '<button>OK</button>' },
      global: { stubs: { teleport: true } },
    })
    const modal = wrapper.find('.ui-modal')
    const children = Array.from(modal.element.children).map(el => el.className)

    const bodyIdx = children.indexOf('ui-modal-body')
    const footerIdx = children.indexOf('ui-modal-footer')
    expect(bodyIdx).toBeGreaterThan(-1)
    expect(footerIdx).toBeGreaterThan(bodyIdx)
  })

  it('should not render header when no title', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true },
      slots: { default: '<p>Body</p>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal-header').exists()).toBe(false)
  })

  it('should not render footer when no footer slot', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true },
      slots: { default: '<p>Body</p>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal-footer').exists()).toBe(false)
  })

  it('should apply ui-modal-has-title class when title is provided', () => {
    const wrapper = mount(UiModal, {
      props: { modelValue: true, title: 'Title' },
      slots: { default: '<p>Body</p>' },
      global: { stubs: { teleport: true } },
    })
    expect(wrapper.find('.ui-modal').classes()).toContain('ui-modal-has-title')
  })
})
