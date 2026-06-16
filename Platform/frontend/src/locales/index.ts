import { createI18n } from 'vue-i18n'
import en from './en'
import zh from './zh'

const savedLocale = localStorage.getItem('locale') || 'zh'

const i18n = createI18n({
  legacy: false,
  locale: savedLocale,
  fallbackLocale: 'en',
  messages: { en, zh },
})

export default i18n

export function toggleLocale() {
  const current = localStorage.getItem('locale') || 'zh'
  const next = current === 'zh' ? 'en' : 'zh'
  localStorage.setItem('locale', next)
  ;(i18n.global.locale as any).value = next
}
