import { createI18n } from 'vue-i18n'
import eu from './locales/eu.json'
import es from './locales/es.json'
import en from './locales/en.json'

function detectLocaleFromPath(): string {
  const parts = window.location.pathname.split('/')
  const candidate = parts[1]
  if (['eu', 'es', 'en'].includes(candidate)) return candidate
  return 'es'
}

export const i18n = createI18n({
  legacy: false,
  locale: detectLocaleFromPath(),
  fallbackLocale: 'es',
  messages: { eu, es, en },
})
