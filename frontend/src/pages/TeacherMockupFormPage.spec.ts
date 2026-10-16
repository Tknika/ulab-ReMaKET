import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { createTestI18n } from '@/test-utils/i18n'
import TeacherMockupFormPage from '@/pages/TeacherMockupFormPage.vue'

const getManagedMockup = vi.fn()
const updateMockup = vi.fn()
const createMockup = vi.fn()

vi.mock('@/api/mockups', () => ({
  getManagedMockup: (...a: unknown[]) => getManagedMockup(...a),
  updateMockup: (...a: unknown[]) => updateMockup(...a),
  createMockup: (...a: unknown[]) => createMockup(...a),
}))

const detail = {
  id: 'm1',
  slug: 'prueba',
  translations: [
    { language: 'ES', name: 'Prueba', short_description: 's', description: 'd' },
  ],
  virtual_machine_url: null,
  vm_username: null,
  vm_password: null,
  is_published: true,
  training_center_id: 'c1',
  training_center_name: 'Centro',
  images: [],
  materials: [],
  practices: [],
  examples: [],
  teaching_resources: [],
  availability_slots: [],
  created_at: '2026-01-01T00:00:00Z',
}

async function mountPage() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div/>' } },
      { path: '/:locale/teacher/mockups', component: { template: '<div/>' } },
      {
        path: '/:locale/teacher/mockups/:mockupId/edit',
        component: TeacherMockupFormPage,
      },
    ],
  })
  await router.push('/es/teacher/mockups/m1/edit')
  await router.isReady()
  return mount(TeacherMockupFormPage, {
    global: { plugins: [router, createTestI18n()] },
  })
}

describe('TeacherMockupFormPage – guardar una práctica', () => {
  beforeEach(() => {
    getManagedMockup.mockReset().mockResolvedValue(structuredClone(detail))
    updateMockup.mockReset().mockResolvedValue(structuredClone(detail))
    createMockup.mockReset().mockResolvedValue(structuredClone(detail))
  })

  it('envía la práctica recién añadida en el payload', async () => {
    const wrapper = await mountPage()
    await flushPromises()

    const editors = wrapper.findAllComponents({ name: 'ResourceTranslationsEditor' })
    expect(editors.length).toBeGreaterThanOrEqual(4)
    const practicesEditor = editors[1]

    practicesEditor.vm.$emit('update:modelValue', [
      {
        translations: [
          {
            language: 'ES',
            title: 'Mi práctica',
            description: 'desc',
            type: null,
            url: null,
            pdf_url: 'https://files.local/p.pdf',
          },
        ],
      },
    ])
    await flushPromises()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(updateMockup).toHaveBeenCalledTimes(1)
    const [, payload] = updateMockup.mock.calls[0]
    expect(payload.practices).toHaveLength(1)
    expect(payload.practices[0].translations[0]).toMatchObject({
      language: 'ES',
      title: 'Mi práctica',
      pdf_url: 'https://files.local/p.pdf',
    })
  })

  it('avisa y no guarda si la práctica tiene título pero no PDF', async () => {
    const wrapper = await mountPage()
    await flushPromises()

    const editors = wrapper.findAllComponents({ name: 'ResourceTranslationsEditor' })
    const practicesEditor = editors[1]

    practicesEditor.vm.$emit('update:modelValue', [
      {
        translations: [
          {
            language: 'ES',
            title: 'Mi práctica',
            description: 'desc',
            type: null,
            url: null,
            pdf_url: '',
          },
        ],
      },
    ])
    await flushPromises()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    // No se envía nada y se muestra un error de validación en vez de fallar en silencio.
    expect(updateMockup).not.toHaveBeenCalled()
    expect(wrapper.find('.alert').exists()).toBe(true)
  })

  it('guarda correctamente cuando la práctica tiene título y PDF', async () => {
    const wrapper = await mountPage()
    await flushPromises()

    const editors = wrapper.findAllComponents({ name: 'ResourceTranslationsEditor' })
    editors[1].vm.$emit('update:modelValue', [
      {
        translations: [
          {
            language: 'ES',
            title: 'Mi práctica',
            description: 'desc',
            type: null,
            url: null,
            pdf_url: 'https://files.local/p.pdf',
          },
        ],
      },
    ])
    await flushPromises()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('.alert').exists()).toBe(false)
    expect(updateMockup).toHaveBeenCalledTimes(1)
  })

  it('ignora una práctica completamente vacía sin bloquear el guardado', async () => {
    const wrapper = await mountPage()
    await flushPromises()

    const editors = wrapper.findAllComponents({ name: 'ResourceTranslationsEditor' })
    editors[1].vm.$emit('update:modelValue', [
      {
        translations: [
          { language: 'ES', title: '', description: '', type: null, url: null, pdf_url: '' },
        ],
      },
    ])
    await flushPromises()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(updateMockup).toHaveBeenCalledTimes(1)
    const [, payload] = updateMockup.mock.calls[0]
    expect(payload.practices).toHaveLength(0)
  })
})
