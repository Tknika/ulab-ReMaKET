import type { Language } from '@/types'

/**
 * Pick the best-matching translation object from an array.
 * Priority: current locale > ES fallback > first available.
 */
export function pickTranslation<T extends { language: Language }>(
  translations: T[],
  currentLocale: string,
): T | null {
  if (!translations.length) return null
  const lang = currentLocale.toUpperCase() as Language
  return (
    translations.find((tr) => tr.language === lang) ??
    translations.find((tr) => tr.language === 'ES') ??
    translations[0]
  )
}
