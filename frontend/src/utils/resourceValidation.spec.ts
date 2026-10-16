import { describe, expect, it } from 'vitest'
import {
  hasIncompleteResources,
  isBlankTranslation,
  isIncompleteTranslation,
  itemHasIncompleteTranslations,
  resourceFile,
} from '@/utils/resourceValidation'

const material = (overrides = {}) => ({
  language: 'ES',
  title: '',
  description: null,
  url: '',
  pdf_url: null,
  ...overrides,
})

const document = (overrides = {}) => ({
  language: 'ES',
  title: '',
  description: '',
  url: null,
  pdf_url: '',
  ...overrides,
})

describe('resourceFile', () => {
  it('usa url para materiales', () => {
    expect(resourceFile(material({ url: ' https://a.pdf ' }), true)).toBe('https://a.pdf')
  })

  it('usa pdf_url para documentos', () => {
    expect(resourceFile(document({ pdf_url: ' https://b.pdf ' }), false)).toBe('https://b.pdf')
  })

  it('devuelve cadena vacía si el campo es null', () => {
    expect(resourceFile(document({ pdf_url: null }), false)).toBe('')
  })
})

describe('isBlankTranslation', () => {
  it('considera vacía una traducción sin título, archivo ni descripción', () => {
    expect(isBlankTranslation(document(), false)).toBe(true)
  })

  it('no la considera vacía si tiene título', () => {
    expect(isBlankTranslation(document({ title: 'P' }), false)).toBe(false)
  })

  it('no la considera vacía si tiene descripción', () => {
    expect(isBlankTranslation(document({ description: 'd' }), false)).toBe(false)
  })

  it('no la considera vacía si tiene archivo', () => {
    expect(isBlankTranslation(document({ pdf_url: 'x.pdf' }), false)).toBe(false)
  })
})

describe('isIncompleteTranslation', () => {
  it('ignora una traducción totalmente vacía', () => {
    expect(isIncompleteTranslation(document(), false)).toBe(false)
  })

  it('marca falta de archivo cuando hay título', () => {
    expect(isIncompleteTranslation(document({ title: 'P' }), false)).toBe(true)
  })

  it('marca falta de título cuando hay archivo', () => {
    expect(isIncompleteTranslation(document({ pdf_url: 'x.pdf' }), false)).toBe(true)
  })

  it('no marca nada si tiene título y archivo', () => {
    expect(
      isIncompleteTranslation(document({ title: 'P', pdf_url: 'x.pdf' }), false),
    ).toBe(false)
  })

  it('trata igual un material con título y sin url', () => {
    expect(isIncompleteTranslation(material({ title: 'M' }), true)).toBe(true)
  })

  it('no marca un material completo', () => {
    expect(
      isIncompleteTranslation(material({ title: 'M', url: 'https://m' }), true),
    ).toBe(false)
  })
})

describe('itemHasIncompleteTranslations', () => {
  it('detecta una traducción incompleta entre varias', () => {
    const item = {
      translations: [
        document({ language: 'ES', title: 'ok', pdf_url: 'a.pdf' }),
        document({ language: 'EU', title: 'falta archivo' }),
      ],
    }
    expect(itemHasIncompleteTranslations(item, false)).toBe(true)
  })

  it('devuelve false si todas están completas o vacías', () => {
    const item = {
      translations: [
        document({ language: 'ES', title: 'ok', pdf_url: 'a.pdf' }),
        document({ language: 'EU' }),
      ],
    }
    expect(itemHasIncompleteTranslations(item, false)).toBe(false)
  })
})

describe('hasIncompleteResources', () => {
  it('devuelve false cuando todo está vacío o completo', () => {
    expect(
      hasIncompleteResources([
        { items: [{ translations: [material()] }], isMaterial: true },
        { items: [{ translations: [document({ title: 'P', pdf_url: 'p.pdf' })] }], isMaterial: false },
      ]),
    ).toBe(false)
  })

  it('detecta un recurso incompleto en cualquier grupo', () => {
    expect(
      hasIncompleteResources([
        { items: [{ translations: [material()] }], isMaterial: true },
        { items: [{ translations: [document({ title: 'P' })] }], isMaterial: false },
      ]),
    ).toBe(true)
  })

  it('devuelve false sin grupos', () => {
    expect(hasIncompleteResources([])).toBe(false)
  })
})
