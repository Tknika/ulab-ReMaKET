import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter, useRoute } from 'vue-router'

export type Locale = 'eu' | 'es' | 'en'
export const LOCALES: Locale[] = ['eu', 'es', 'en']

export function useLocale() {
  const { locale } = useI18n()
  const router = useRouter()
  const route = useRoute()

  const currentLocale = computed<Locale>(() => locale.value as Locale)

  function setLocale(newLocale: Locale): void {
    const currentPath = route.path
    const segments = currentPath.split('/')
    // segments[1] is the locale prefix
    if (LOCALES.includes(segments[1] as Locale)) {
      segments[1] = newLocale
    } else {
      segments.splice(1, 0, newLocale)
    }
    locale.value = newLocale
    router.push(segments.join('/') || `/${newLocale}`)
  }

  return {
    currentLocale,
    locales: LOCALES,
    setLocale,
  }
}
