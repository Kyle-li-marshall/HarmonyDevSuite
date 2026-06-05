import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import { Toast } from './ui'
import './assets/style.css'
import './ui/ui.css'

const app = createApp(App)

app.config.errorHandler = (err, _instance, info) => {
  console.error('[Vue Error]', err, info)
  Toast.error(`应用错误: ${err instanceof Error ? err.message : String(err)}`)
}

window.onerror = (message, _source, _lineno, _colno, error) => {
  console.error('[Global Error]', error || message)
  Toast.error(`运行时错误: ${error?.message || String(message)}`)
}

window.onunhandledrejection = (event: PromiseRejectionEvent) => {
  console.error('[Unhandled Rejection]', event.reason)
  Toast.error(`异步错误: ${event.reason?.message || String(event.reason)}`)
}

app.use(router).mount('#app')
