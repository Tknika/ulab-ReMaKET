import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ResourceTranslationsEditor from '@/components/ResourceTranslationsEditor.vue'
import { createTestI18n } from '@/test-utils/i18n'
import type { ResourceItem } from '@/components/ResourceTranslationsEditor.vue'

const global = { plugins: [createTestI18n()] }

function mountEditor(
  kind: 'material' | 'document',
  modelValue: ResourceItem[] = [],
  extra: Record<string, unknown> = {},
) {
  return mount(ResourceTranslationsEditor, {
    props: {
      kind,
      title: 'Recursos',
      addLabel: 'Añadir',
      itemLabel: 'Recurso',
      defaultLanguage: 'ES',
      modelValue,
      ...extra,
    },
    global,
  })
}

/** Devuelve el último valor emitido por update:modelValue. */
function lastEmitted(wrapper: ReturnType<typeof mountEditor>): ResourceItem[] {
  const events = wrapper.emitted('update:modelValue')
  return events?.[events.length - 1]?.[0] as ResourceItem[]
}

const materialItem = (
  overrides: Partial<ResourceItem['translations'][0]> = {},
): ResourceItem => ({
  translations: [
    {
      language: 'ES',
      title: 'M',
      description: null,
      type: 'URL',
      url: '',
      pdf_url: null,
      ...overrides,
    },
  ],
})

const documentItem = (
  overrides: Partial<ResourceItem['translations'][0]> = {},
): ResourceItem => ({
  translations: [
    {
      language: 'ES',
      title: 'D',
      description: '',
      type: null,
      url: null,
      pdf_url: '',
      ...overrides,
    },
  ],
})

describe('ResourceTranslationsEditor', () => {
  it('muestra el título y el botón de añadir', () => {
    const wrapper = mountEditor('material')
    expect(wrapper.text()).toContain('Recursos')
    expect(wrapper.text()).toContain('Añadir')
  })

  it('no renderiza items cuando el modelo está vacío', () => {
    const wrapper = mountEditor('material')
    expect(wrapper.findAll('.btn-icon--danger')).toHaveLength(0)
  })

  it('añade un material con type URL y url vacía', async () => {
    const wrapper = mountEditor('material')
    await wrapper.find('button.button-secondary').trigger('click')
    const emitted = lastEmitted(wrapper)
    expect(emitted).toHaveLength(1)
    expect(emitted[0].translations[0]).toMatchObject({
      language: 'ES',
      type: 'URL',
      url: '',
      pdf_url: null,
    })
  })

  it('añade un documento con pdf_url vacía', async () => {
    const wrapper = mountEditor('document')
    await wrapper.find('button.button-secondary').trigger('click')
    const emitted = lastEmitted(wrapper)
    expect(emitted[0].translations[0]).toMatchObject({
      language: 'ES',
      type: null,
      url: null,
      pdf_url: '',
    })
  })

  it('renderiza un item existente con su título', () => {
    const wrapper = mountEditor('material', [materialItem({ title: 'Material uno' })])
    expect(wrapper.text()).toContain('Material uno')
  })

  it('usa el itemLabel con índice si no hay título', () => {
    const wrapper = mountEditor('material', [materialItem({ title: '' })])
    expect(wrapper.text()).toContain('Recurso #1')
  })

  it('muestra el selector de tipo solo para materiales', () => {
    const wrapper = mountEditor('material', [materialItem()])
    // Un select de idioma + un select de tipo
    expect(wrapper.findAll('select').length).toBeGreaterThanOrEqual(2)
  })

  it('no muestra el selector de tipo para documentos', () => {
    const wrapper = mountEditor('document', [documentItem()])
    // Solo el select de idioma
    expect(wrapper.findAll('select')).toHaveLength(1)
  })

  it('elimina un item', async () => {
    const wrapper = mountEditor('material', [materialItem()])
    await wrapper.find('.btn-icon--danger').trigger('click')
    expect(lastEmitted(wrapper)).toHaveLength(0)
  })

  it('añade una traducción con el siguiente idioma libre', async () => {
    const wrapper = mountEditor('material', [materialItem()])
    const buttons = wrapper.findAll('button.button-secondary')
    await buttons[buttons.length - 1].trigger('click')
    const emitted = lastEmitted(wrapper)
    expect(emitted[0].translations).toHaveLength(2)
    expect(emitted[0].translations[1].language).toBe('EU')
  })

  it('elimina una traducción concreta', async () => {
    const wrapper = mountEditor('material', [
      {
        translations: [
          { language: 'ES', title: 'M', description: null, type: 'URL', url: '', pdf_url: null },
          { language: 'EU', title: 'M2', description: null, type: 'URL', url: '', pdf_url: null },
        ],
      },
    ])
    const removeButtons = wrapper.findAll('.btn-icon--danger')
    // El primero elimina el item; el siguiente, la traducción
    await removeButtons[1].trigger('click')
    const emitted = lastEmitted(wrapper)
    expect(emitted[0].translations).toHaveLength(1)
  })

  it('usa textarea en la descripción cuando multilineDescription', () => {
    const wrapper = mountEditor('document', [documentItem()], {
      multilineDescription: true,
    })
    expect(wrapper.find('textarea').exists()).toBe(true)
  })

  it('usa input en la descripción del material', () => {
    const wrapper = mountEditor('material', [materialItem()])
    expect(wrapper.find('textarea').exists()).toBe(false)
  })

  describe('indicador visual de recurso incompleto', () => {
    it('no marca nada cuando el recurso está vacío', () => {
      const wrapper = mountEditor('document', [
        { translations: [{ language: 'ES', title: '', description: '', type: null, url: null, pdf_url: '' }] },
      ])
      expect(wrapper.find('.field--error').exists()).toBe(false)
      expect(wrapper.find('.resource-incomplete').exists()).toBe(false)
    })

    it('no marca nada cuando el recurso está completo', () => {
      const wrapper = mountEditor('document', [
        documentItem({ title: 'Práctica', pdf_url: 'https://p.pdf' }),
      ])
      expect(wrapper.find('.field--error').exists()).toBe(false)
      expect(wrapper.find('.resource-incomplete').exists()).toBe(false)
    })

    it('marca el campo del título cuando falta', () => {
      const wrapper = mountEditor('document', [
        documentItem({ title: '', pdf_url: 'https://p.pdf' }),
      ])
      expect(wrapper.find('.field--error').exists()).toBe(true)
      expect(wrapper.find('.resource-incomplete').exists()).toBe(true)
    })

    it('marca el campo del archivo cuando falta', () => {
      const wrapper = mountEditor('document', [
        documentItem({ title: 'Práctica', pdf_url: '' }),
      ])
      expect(wrapper.find('.field--error').exists()).toBe(true)
      expect(wrapper.find('.resource-incomplete').exists()).toBe(true)
    })

    it('muestra el texto de ayuda en el campo que falta', () => {
      const wrapper = mountEditor('document', [
        documentItem({ title: 'Práctica', pdf_url: '' }),
      ])
      expect(wrapper.findAll('.field-error-text').length).toBeGreaterThan(0)
    })

    it('marca el material sin url', () => {
      const wrapper = mountEditor('material', [materialItem({ title: 'M', url: '' })])
      expect(wrapper.find('.resource-incomplete').exists()).toBe(true)
    })

    it('no marca un material completo', () => {
      const wrapper = mountEditor('material', [
        materialItem({ title: 'M', url: 'https://mat.local' }),
      ])
      expect(wrapper.find('.resource-incomplete').exists()).toBe(false)
    })
  })
})
