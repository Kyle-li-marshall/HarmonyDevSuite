import { createApp, h, ref, Transition } from 'vue'

interface ToastItem {
  id: number
  message: string
  type: 'success' | 'error' | 'warning' | 'info'
}

let container: HTMLElement | null = null
let toasts = ref<ToastItem[]>([])
let nextId = 0

function ensureContainer() {
  if (container) return
  container = document.createElement('div')
  container.className = 'ui-toast-container'
  document.body.appendChild(container)
  const app = createApp({
    setup() {
      return () => h('div', {}, toasts.value.map(t =>
        h(Transition, { name: 'toast-fade', key: t.id }, () =>
          h('div', { class: `ui-toast ui-toast-${t.type}` }, [
            h('span', { class: 'ui-toast-icon' }, t.type === 'success' ? '✓' : t.type === 'error' ? '✕' : t.type === 'warning' ? '!' : 'i'),
            h('span', { class: 'ui-toast-msg' }, t.message),
          ])
        )
      ))
    }
  })
  app.mount(container)
}

function show(message: string, type: ToastItem['type'] = 'info', duration = 3000) {
  ensureContainer()
  const id = nextId++
  toasts.value.push({ id, message, type })
  setTimeout(() => {
    toasts.value = toasts.value.filter(t => t.id !== id)
  }, duration)
}

export const Toast = {
  success(msg: string) { show(msg, 'success') },
  error(msg: string) { show(msg, 'error') },
  warning(msg: string) { show(msg, 'warning') },
  info(msg: string) { show(msg, 'info') },
}

interface ConfirmItem {
  id: number
  message: string
  title: string
  resolve: () => void
  reject: (reason: string) => void
}

let confirmContainer: HTMLElement | null = null
let confirms = ref<ConfirmItem[]>([])
let confirmNextId = 0

function ensureConfirmContainer() {
  if (confirmContainer) return
  confirmContainer = document.createElement('div')
  confirmContainer.className = 'ui-confirm-container'
  document.body.appendChild(confirmContainer)
  const app = createApp({
    setup() {
      return () => {
        const items = confirms.value
        if (items.length === 0) return null
        return h('div', {
          class: 'ui-confirm-mask',
          onClick: (event: MouseEvent) => {
            if (event.target !== event.currentTarget) return
            const item = confirms.value[confirms.value.length - 1]
            if (!item) return
            confirms.value = confirms.value.filter(c => c.id !== item.id)
            item.reject('cancel')
          }
        }, [
          h('div', { class: 'ui-confirm-stack' }, items.map((item, index) =>
            h('div', {
              class: 'ui-confirm-dialog',
              key: item.id,
              style: { zIndex: 3001 + index }
            }, [
              h('div', { class: 'ui-confirm-title' }, item.title),
              h('div', { class: 'ui-confirm-msg' }, item.message),
              h('div', { class: 'ui-confirm-actions' }, [
                h('button', { class: 'ui-btn', onClick: () => {
                  confirms.value = confirms.value.filter(c => c.id !== item.id)
                  item.reject('cancel')
                }}, '取消'),
                h('button', { class: 'ui-btn ui-btn-primary', onClick: () => {
                  confirms.value = confirms.value.filter(c => c.id !== item.id)
                  item.resolve()
                }}, '确认'),
              ]),
            ])
          ))
        ])
      }
    }
  })
  app.mount(confirmContainer)
}

export function confirm(message: string, title = '确认', _opts?: Record<string, any>): Promise<void> {
  ensureConfirmContainer()
  return new Promise((resolve, reject) => {
    confirms.value.push({
      id: confirmNextId++,
      message,
      title,
      resolve,
      reject,
    })
  })
}
