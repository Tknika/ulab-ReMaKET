import { describe, expect, it } from 'vitest'
import {
  LANGUAGES,
  LANGUAGE_LABELS,
  languageLabel,
  nextLanguage,
} from '@/utils/languages'

describe('LANGUAGES', () => {
  it('contiene los tres idiomas soportados en orden', () => {
    expect(LANGUAGES).toEqual(['EU', 'ES', 'EN'])
  })
})

describe('LANGUAGE_LABELS', () => {
  it('tiene etiqueta para cada idioma', () => {
    for (const lang of LANGUAGES) {
      expect(LANGUAGE_LABELS[lang]).toBeTruthy()
    }
  })
})

describe('languageLabel', () => {
  it('devuelve la etiqueta legible', () => {
    expect(languageLabel('ES')).toContain('Castellano')
    expect(languageLabel('EU')).toContain('Euskera')
    expect(languageLabel('EN')).toContain('English')
  })

  it('devuelve el propio código si no se reconoce', () => {
    expect(languageLabel('XX')).toBe('XX')
  })
})

describe('nextLanguage', () => {
  it('devuelve el primer idioma libre', () => {
    expect(nextLanguage([])).toBe('EU')
    expect(nextLanguage(['EU'])).toBe('ES')
    expect(nextLanguage(['EU', 'ES'])).toBe('EN')
  })

  it('devuelve ES cuando todos están usados', () => {
    expect(nextLanguage(['EU', 'ES', 'EN'])).toBe('ES')
  })

  it('ignora el orden de los idiomas ya usados', () => {
    expect(nextLanguage(['EN', 'EU'])).toBe('ES')
  })
})
