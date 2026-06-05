import { defineComponent, h, ref, computed, watch, Teleport, Transition, type PropType, onBeforeUnmount } from 'vue'

export const UiButton = defineComponent({
  props: {
    type: { type: String, default: 'default' },
    size: { type: String, default: 'default' },
    disabled: Boolean,
    loading: Boolean,
    text: Boolean,
  },
  emits: ['click'],
  setup(props, { slots, emit }) {
    return () => h('button', {
      class: ['ui-btn', `ui-btn-${props.type}`, `ui-btn-${props.size}`, {
        'ui-btn-text': props.text, 'ui-btn-loading': props.loading, 'ui-btn-disabled': props.disabled
      }],
      disabled: props.disabled || props.loading,
      onClick: (e: Event) => { if (!props.disabled && !props.loading) emit('click', e) }
    }, [
      props.loading ? h('span', { class: 'ui-btn-spinner' }) : null,
      slots.default?.()
    ])
  }
})

export const UiTag = defineComponent({
  props: {
    type: { type: String, default: 'info' },
    size: { type: String, default: 'default' },
    effect: { type: String, default: 'light' },
  },
  setup(props, { slots }) {
    return () => h('span', {
      class: ['ui-tag', `ui-tag-${props.type}`, `ui-tag-${props.size}`, `ui-tag-${props.effect}`]
    }, slots.default?.())
  }
})

export const UiInput = defineComponent({
  props: {
    modelValue: { type: [String, Number], default: '' },
    type: { type: String, default: 'text' },
    placeholder: String,
    rows: { type: Number, default: 3 },
    readonly: Boolean,
    disabled: Boolean,
    clearable: Boolean,
    size: String,
    list: String,
  },
  emits: ['update:modelValue', 'focus', 'blur', 'input'],
  setup(props, { emit }) {
    return () => {
      if (props.type === 'textarea') {
        return h('textarea', {
          class: 'ui-input ui-input-textarea',
          value: props.modelValue,
          placeholder: props.placeholder,
          rows: props.rows,
          readonly: props.readonly,
          disabled: props.disabled,
          onInput: (e: Event) => {
            const val = (e.target as HTMLTextAreaElement).value
            emit('update:modelValue', val)
            emit('input', val)
          },
          onFocus: (e: FocusEvent) => emit('focus', e),
          onBlur: (e: FocusEvent) => emit('blur', e),
        })
      }
      return h('div', { class: ['ui-input-wrap', { 'ui-input-clearable': props.clearable }] }, [
        h('input', {
          class: 'ui-input',
          type: props.type,
          value: props.modelValue,
          placeholder: props.placeholder,
          readonly: props.readonly,
          disabled: props.disabled,
          list: props.list,
          onInput: (e: Event) => {
            const val = (e.target as HTMLInputElement).value
            emit('update:modelValue', val)
            emit('input', val)
          },
          onFocus: (e: FocusEvent) => emit('focus', e),
          onBlur: (e: FocusEvent) => emit('blur', e),
        }),
        props.clearable && props.modelValue ? h('button', {
          class: 'ui-input-clear',
          onClick: () => emit('update:modelValue', ''),
          innerHTML: '<svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2 2l8 8M10 2l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>'
        }) : null,
      ])
    }
  }
})

export const UiInputNumber = defineComponent({
  props: {
    modelValue: { type: Number, default: undefined },
    min: { type: Number, default: 0 },
    placeholder: String,
  },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    return () => h('input', {
      class: 'ui-input ui-input-number',
      type: 'number',
      value: props.modelValue,
      min: props.min,
      placeholder: props.placeholder,
      onInput: (e: Event) => {
        const v = (e.target as HTMLInputElement).value
        emit('update:modelValue', v ? Number(v) : undefined)
      },
    })
  }
})

export const UiSelect = defineComponent({
  props: {
    modelValue: { type: [String, Number], default: '' },
    placeholder: String,
    clearable: Boolean,
    size: String,
    options: { type: Array as PropType<{ label: string; value: string | number }[]>, default: () => [] },
  },
  emits: ['update:modelValue', 'change'],
  setup(props, { emit }) {
    const open = ref(false)
    const wrapRef = ref<HTMLElement>()

    const handleClickOutside = (e: MouseEvent) => {
      if (wrapRef.value && !wrapRef.value.contains(e.target as Node)) open.value = false
    }

    if (typeof document !== 'undefined') {
      document.addEventListener('click', handleClickOutside)
    }

    onBeforeUnmount(() => {
      if (typeof document !== 'undefined') {
        document.removeEventListener('click', handleClickOutside)
      }
    })

    const displayLabel = computed(() => {
      const opt = props.options.find(o => o.value === props.modelValue)
      return opt ? opt.label : (props.modelValue as string)
    })

    return () => h('div', {
      class: ['ui-select', { 'ui-select-open': open.value }],
      ref: wrapRef,
      onClick: (e: Event) => { e.stopPropagation(); open.value = !open.value },
    }, [
      h('div', { class: 'ui-select-trigger' }, [
        h('span', { class: props.modelValue ? 'ui-select-value' : 'ui-select-placeholder' },
          displayLabel.value || props.placeholder || '请选择'),
        props.clearable && props.modelValue
          ? h('span', {
              class: 'ui-select-clear',
              onClick: (e: Event) => { e.stopPropagation(); emit('update:modelValue', ''); emit('change', '') }
            }, '×')
          : h('span', { class: 'ui-select-arrow', innerHTML: '<svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M3 4.5l3 3 3-3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>' }),
      ]),
      open.value ? h('div', { class: 'ui-select-dropdown' },
        props.options.map(opt =>
          h('div', {
            class: ['ui-select-option', { 'ui-select-option-active': opt.value === props.modelValue }],
            key: opt.value,
            onClick: (e: Event) => {
              e.stopPropagation()
              emit('update:modelValue', opt.value)
              emit('change', opt.value)
              open.value = false
            }
          }, opt.label)
        )
      ) : null,
    ])
  }
})

export const UiCheckbox = defineComponent({
  props: {
    modelValue: Boolean,
    indeterminate: Boolean,
  },
  emits: ['update:modelValue', 'change'],
  setup(props, { emit }) {
    return () => h('label', {
      class: ['ui-checkbox', { 'ui-checkbox-checked': props.modelValue, 'ui-checkbox-indeterminate': props.indeterminate }],
      onClick: (e: Event) => {
        e.preventDefault()
        const next = !props.modelValue
        emit('update:modelValue', next)
        emit('change', next)
      }
    }, [
      h('span', { class: 'ui-checkbox-box' }, [
        props.modelValue && !props.indeterminate
          ? h('svg', { width: 12, height: 12, viewBox: '0 0 12 12', fill: 'none', innerHTML: '<path d="M2 6l3 3 5-5" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>' })
          : props.indeterminate
          ? h('svg', { width: 12, height: 12, viewBox: '0 0 12 12', fill: 'none', innerHTML: '<path d="M3 6h6" stroke="white" stroke-width="2" stroke-linecap="round"/>' })
          : null,
      ]),
    ])
  }
})

export const UiModal = defineComponent({
  props: {
    modelValue: Boolean,
    title: String,
    width: { type: [String, Number], default: 520 },
    closeOnClickModal: { type: Boolean, default: true },
  },
  emits: ['update:modelValue', 'close'],
  setup(props, { slots, emit, attrs }) {
    function close() {
      emit('update:modelValue', false)
      emit('close')
    }
    const modalClass = computed(() => {
      const classes: string[] = ['ui-modal']
      if (props.title || slots.header) classes.push('ui-modal-has-title')
      if (attrs.class) classes.push(attrs.class as string)
      return classes
    })
    return () => props.modelValue ? h(Teleport, { to: 'body' }, [
      h(Transition, { name: 'modal-fade' }, () =>
        h('div', { class: 'ui-modal-mask', onClick: props.closeOnClickModal ? close : undefined }, [
          h('div', {
            class: modalClass.value,
            style: { width: typeof props.width === 'number' ? props.width + 'px' : props.width },
            onClick: (e: Event) => e.stopPropagation()
          }, [
            slots.header
              ? h('div', { class: 'ui-modal-header' }, slots.header())
              : props.title
                ? h('div', { class: 'ui-modal-header' }, [
                    h('span', { class: 'ui-modal-title' }, props.title),
                  ])
                : null,
            h('button', { class: 'ui-modal-close', onClick: close, innerHTML: '<svg width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M3 3l8 8M11 3l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>' }),
            h('div', { class: 'ui-modal-body' }, slots.default?.()),
            slots.footer ? h('div', { class: 'ui-modal-footer' }, slots.footer()) : null,
          ])
        ])
      )
    ]) : null
  }
})

export const UiProgress = defineComponent({
  props: {
    percentage: { type: Number, default: 0 },
    showText: { type: Boolean, default: true },
    strokeWidth: { type: Number, default: 6 },
  },
  setup(props) {
    return () => h('div', { class: 'ui-progress' }, [
      h('div', { class: 'ui-progress-bar', style: { height: props.strokeWidth + 'px' } }, [
        h('div', { class: 'ui-progress-inner', style: { width: props.percentage + '%' } }),
      ]),
    ])
  }
})

export const UiPagination = defineComponent({
  props: {
    total: { type: Number, default: 0 },
    pageSize: { type: Number, default: 20 },
    currentPage: { type: Number, default: 1 },
  },
  emits: ['update:currentPage'],
  setup(props, { emit }) {
    const totalPages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))

    function getPages(): (number | string)[] {
      const total = totalPages.value
      const current = props.currentPage
      if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1)
      const pages: (number | string)[] = [1]
      if (current > 3) pages.push('...')
      const start = Math.max(2, current - 1)
      const end = Math.min(total - 1, current + 1)
      for (let i = start; i <= end; i++) pages.push(i)
      if (current < total - 2) pages.push('...')
      if (total > 1) pages.push(total)
      return pages
    }

    return () => {
      if (totalPages.value <= 1) return null
      return h('div', { class: 'ui-pagination' }, [
        h('button', {
          class: ['ui-pagination-btn', { disabled: props.currentPage <= 1 }],
          disabled: props.currentPage <= 1,
          onClick: () => emit('update:currentPage', props.currentPage - 1),
          innerHTML: '<svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M7.5 3L4.5 6l3 3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        }),
        ...getPages().map(p =>
          typeof p === 'string'
            ? h('span', { class: 'ui-pagination-ellipsis' }, '...')
            : h('button', {
                class: ['ui-pagination-btn', { active: p === props.currentPage }],
                onClick: () => emit('update:currentPage', p),
              }, String(p))
        ),
        h('button', {
          class: ['ui-pagination-btn', { disabled: props.currentPage >= totalPages.value }],
          disabled: props.currentPage >= totalPages.value,
          onClick: () => emit('update:currentPage', props.currentPage + 1),
          innerHTML: '<svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M4.5 3l3 3-3 3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        }),
        h('span', { class: 'ui-pagination-info' }, `${props.total} 条`),
      ])
    }
  }
})

export const UiImageViewer = defineComponent({
  props: {
    urlList: { type: Array as PropType<string[]>, default: () => [] },
  },
  emits: ['close'],
  setup(props, { emit }) {
    return () => props.urlList.length ? h(Teleport, { to: 'body' }, [
      h('div', { class: 'ui-image-viewer', onClick: () => emit('close') }, [
        h('button', { class: 'ui-image-viewer-close', innerHTML: '<svg width="20" height="20" viewBox="0 0 20 20" fill="none"><path d="M4 4l12 12M16 4L4 16" stroke="white" stroke-width="2" stroke-linecap="round"/></svg>' }),
        ...props.urlList.map(url => h('img', { src: url, class: 'ui-image-viewer-img', onClick: (e: Event) => e.stopPropagation() })),
      ])
    ]) : null
  }
})
