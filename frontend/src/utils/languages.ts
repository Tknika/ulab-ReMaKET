import type { Language } from '@/types'

/** Orden canónico de idiomas soportados. */
export const LANGUAGES: Language[] = ['EU', 'ES', 'EN']

/** Etiquetas legibles (con bandera) para cada idioma. */
export const LANGUAGE_LABELS: Record<Language, string> = {
  EU: '🇪🇺 Euskera',
  ES: '🇪🇸 Castellano',
  EN: '🇬🇧 English',
}

/** Devuelve la etiqueta legible de un idioma, con fallback al propio código. */
export function languageLabel(language: string): string {
  return LANGUAGE_LABELS[language as Language] ?? language
}

/** Devuelve el primer idioma de [EU, ES, EN] que no esté ya en uso. */
export function nextLanguage(existing: string[]): Language {
  return LANGUAGES.find((l) => !existing.includes(l)) ?? 'ES'
}
