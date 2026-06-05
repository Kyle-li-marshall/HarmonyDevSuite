import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import {
  IconHome, IconDocument, IconFolder, IconList, IconSetting,
  IconArrowLeft, IconLoading, IconMonitor, IconSearch, IconChat,
  IconPlus, IconCircleCheck, IconCircleClose, IconSuccess,
  IconCircleCloseFilled, IconClose, IconCaretRight, IconCheck,
  IconWarning, IconRefresh, IconCalendar, IconClock, IconSparkles, IconChart
} from '@/ui/icons'

const allIcons = [
  { name: 'IconHome', component: IconHome },
  { name: 'IconDocument', component: IconDocument },
  { name: 'IconFolder', component: IconFolder },
  { name: 'IconList', component: IconList },
  { name: 'IconSetting', component: IconSetting },
  { name: 'IconArrowLeft', component: IconArrowLeft },
  { name: 'IconLoading', component: IconLoading },
  { name: 'IconMonitor', component: IconMonitor },
  { name: 'IconSearch', component: IconSearch },
  { name: 'IconChat', component: IconChat },
  { name: 'IconPlus', component: IconPlus },
  { name: 'IconCircleCheck', component: IconCircleCheck },
  { name: 'IconCircleClose', component: IconCircleClose },
  { name: 'IconSuccess', component: IconSuccess },
  { name: 'IconCircleCloseFilled', component: IconCircleCloseFilled },
  { name: 'IconClose', component: IconClose },
  { name: 'IconCaretRight', component: IconCaretRight },
  { name: 'IconCheck', component: IconCheck },
  { name: 'IconWarning', component: IconWarning },
  { name: 'IconRefresh', component: IconRefresh },
  { name: 'IconCalendar', component: IconCalendar },
  { name: 'IconClock', component: IconClock },
  { name: 'IconSparkles', component: IconSparkles },
  { name: 'IconChart', component: IconChart },
]

describe('Icon components', () => {
  it('should export 24 icons', () => {
    expect(allIcons).toHaveLength(24)
  })

  allIcons.forEach(({ name, component }) => {
    describe(name, () => {
      it('should render svg element', () => {
        const wrapper = mount(component)
        expect(wrapper.find('svg').exists()).toBe(true)
      })

      it('should use default size 16', () => {
        const wrapper = mount(component)
        const svg = wrapper.find('svg')
        expect(svg.attributes('width')).toBe('16')
        expect(svg.attributes('height')).toBe('16')
      })

      it('should accept custom size', () => {
        const wrapper = mount(component, { props: { size: 24 } })
        const svg = wrapper.find('svg')
        expect(svg.attributes('width')).toBe('24')
        expect(svg.attributes('height')).toBe('24')
      })

      it('should accept string size', () => {
        const wrapper = mount(component, { props: { size: '32' } })
        const svg = wrapper.find('svg')
        expect(svg.attributes('width')).toBe('32')
        expect(svg.attributes('height')).toBe('32')
      })

      it('should have viewBox attribute', () => {
        const wrapper = mount(component)
        const svg = wrapper.find('svg')
        expect(svg.attributes('viewbox') || svg.attributes('viewBox')).toBeDefined()
      })

      it('should have fill="none"', () => {
        const wrapper = mount(component)
        expect(wrapper.find('svg').attributes('fill')).toBe('none')
      })
    })
  })
})
