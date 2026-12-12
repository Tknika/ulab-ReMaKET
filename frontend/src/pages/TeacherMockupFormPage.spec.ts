import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { createTestI18n } from '@/test-utils/i18n'
import TeacherMockupFormPage from '@/pages/TeacherMockupFormPage.vue'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

const getManagedMockup = vi.fn()
const updateMockup = vi.fn()
const createMockup = vi.fn()
const listIsardTemplates = vi.fn()
const listCenterGateways = vi.fn()

vi.mock('@/api/gateways', () => ({
  listCenterGateways: (...a: unknown[]) => listCenterGateways(...a),
}))

vi.mock('@/api/mockups', () => ({
  getManagedMockup: (...a: unknown[]) => getManagedMockup(...a),
  updateMockup: (...a: unknown[]) => updateMockup(...a),
  createMockup: (...a: unknown[]) => createMockup(...a),
  listIsardTemplates: (...a: unknown[]) => listIsardTemplates(...a),
}))

const detail = {
  id: 'm1',
  slug: 'prueba',
  translations: [
    { language: 'ES', name: 'Prueba', short_description: 's', description: 'd' },
  ],
  isard_template_id: null,
  isard_template_name: null,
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
  network: {
    subnet: '192.168.88.0/24',
    router_ip: '192.168.88.1',
    dhcp_enabled: true,
    dhcp_start: '192.168.88.100',
    dhcp_end: '192.168.88.199',
    devices: [],
    published_subnet: null,
  },
}

let query = createTestQuery()

async function mountPage() {
  query = createTestQuery()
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
    global: { plugins: [router, createTestI18n(), query.plugin] },
  })
}

describe('TeacherMockupFormPage – guardar una práctica', () => {
  beforeEach(() => {
    getManagedMockup.mockReset().mockResolvedValue(structuredClone(detail))
    updateMockup.mockReset().mockResolvedValue(structuredClone(detail))
    createMockup.mockReset().mockResolvedValue(structuredClone(detail))
    listCenterGateways.mockReset().mockResolvedValue([])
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

describe('TeacherMockupFormPage – plantilla de IsardVDI', () => {
  beforeEach(() => {
    getManagedMockup.mockReset().mockResolvedValue(structuredClone(detail))
    updateMockup.mockReset().mockResolvedValue(structuredClone(detail))
    listIsardTemplates.mockReset().mockResolvedValue([])
  })

  async function submit(wrapper: Awaited<ReturnType<typeof mountPage>>) {
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    return updateMockup.mock.calls[0][1]
  }

  it('conserva la plantilla guardada y no envía el nombre', async () => {
    getManagedMockup.mockResolvedValue({
      ...structuredClone(detail),
      isard_template_id: 't-plc',
      isard_template_name: 'PLC Siemens',
    })
    const wrapper = await mountPage()
    await flushPromises()

    const select = wrapper.findComponent({ name: 'TemplateSelect' })
    expect((select.find('input').element as HTMLInputElement).value).toBe('PLC Siemens')

    const payload = await submit(wrapper)
    expect(payload.isard_template_id).toBe('t-plc')
    expect(payload).not.toHaveProperty('isard_template_name')
  })

  it('envía el identificador de la plantilla elegida', async () => {
    const wrapper = await mountPage()
    await flushPromises()

    wrapper.findComponent({ name: 'TemplateSelect' }).vm.$emit('select', {
      id: 't-cnc',
      name: 'CNC Fanuc',
      description: null,
      owner: null,
      group: null,
    })
    await flushPromises()

    const payload = await submit(wrapper)
    expect(payload.isard_template_id).toBe('t-cnc')
    expect(payload).not.toHaveProperty('isard_template_name')
  })

  it('envía null al quitar la plantilla', async () => {
    getManagedMockup.mockResolvedValue({
      ...structuredClone(detail),
      isard_template_id: 't-plc',
      isard_template_name: 'PLC Siemens',
    })
    const wrapper = await mountPage()
    await flushPromises()

    wrapper.findComponent({ name: 'TemplateSelect' }).vm.$emit('select', null)
    await flushPromises()

    expect((await submit(wrapper)).isard_template_id).toBeNull()
  })
})

describe('TeacherMockupFormPage – gateway de la maqueta', () => {
  const base = { tunnel: 'UP', last_seen_at: null, tunnel_handshake_at: null, connection: 'ONLINE' }

  beforeEach(() => {
    getManagedMockup.mockReset().mockResolvedValue({
      ...structuredClone(detail),
      gateway: { ...base, id: 'g1', name: 'hex-01' },
    })
    updateMockup.mockReset().mockResolvedValue(structuredClone(detail))
    listCenterGateways.mockReset().mockResolvedValue([
      { ...base, id: 'g1', name: 'hex-01', mockup_id: 'm1', mockup_name: 'Prueba' },
      { ...base, id: 'g2', name: 'hex-02', mockup_id: null, mockup_name: null },
      { ...base, id: 'g3', name: 'hex-03', mockup_id: 'otra', mockup_name: 'Otra' },
    ])
  })

  it('ofrece el gateway actual y los libres, y lo envía al guardar', async () => {
    const wrapper = await mountPage()
    await flushPromises()

    const select = wrapper.get('#mockup-gateway')
    const options = select.findAll('option').map((o) => o.attributes('value') ?? '')
    expect(options.filter(Boolean)).toEqual(['g1', 'g2'])
    expect((select.element as HTMLSelectElement).value).toBe('g1')

    await select.setValue('g2')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    const [, payload] = updateMockup.mock.calls[0]
    expect(payload.gateway_id).toBe('g2')
  })
})

describe('TeacherMockupFormPage – red de la maqueta', () => {
  const base = { tunnel: 'UP', last_seen_at: null, tunnel_handshake_at: null, connection: 'ONLINE' }

  beforeEach(() => {
    getManagedMockup.mockReset().mockResolvedValue({
      ...structuredClone(detail),
      gateway: { ...base, id: 'g1', name: 'hex-01' },
      network: {
        ...structuredClone(detail.network),
        subnet: '192.168.0.0/24',
        router_ip: '192.168.0.254',
        devices: [{ name: 'PLC', ip: '192.168.0.10', published_ip: '10.3.5.10' }],
        published_subnet: '10.3.5.0/24',
      },
    })
    updateMockup.mockReset().mockResolvedValue(structuredClone(detail))
    listCenterGateways.mockReset().mockResolvedValue([
      { ...base, id: 'g1', name: 'hex-01', mockup_id: 'm1', mockup_name: 'Prueba' },
    ])
  })

  it('muestra cómo se ve cada equipo desde IsardVDI y envía la red al guardar', async () => {
    const wrapper = await mountPage()
    await flushPromises()

    expect(wrapper.text()).toContain('10.3.5.10')
    await wrapper.get('#net-router').setValue(' 192.168.0.1 ')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    const [, payload] = updateMockup.mock.calls[0]
    expect(payload.network).toEqual({
      subnet: '192.168.0.0/24',
      router_ip: '192.168.0.1',
      dhcp_enabled: true,
      dhcp_start: '192.168.88.100',
      dhcp_end: '192.168.88.199',
      devices: [{ name: 'PLC', ip: '192.168.0.10' }],
    })
  })

  it('el estado de los equipos se actualiza solo sin perder lo que se está editando', async () => {
    const wrapper = await mountPage()
    await flushPromises()
    expect(wrapper.text()).toContain('network.device_unknown')
    await wrapper.get('#net-router').setValue('192.168.0.1')

    const saved = await getManagedMockup.mock.results[0].value
    getManagedMockup.mockResolvedValue({
      ...saved,
      network: { ...saved.network, devices: [{ ...saved.network.devices[0], reachable: true }] },
    })
    await applyServerEvent(query.client, { type: 'mockup.devices_changed', mockup_id: 'm1' })
    await flushPromises()

    expect(getManagedMockup).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('network.device_up')
    expect((wrapper.get('#net-router').element as HTMLInputElement).value).toBe('192.168.0.1')
  })
})

describe('TeacherMockupFormPage – error al guardar', () => {
  beforeEach(() => {
    getManagedMockup.mockReset().mockResolvedValue(structuredClone(detail))
    updateMockup.mockReset()
    listIsardTemplates.mockReset().mockResolvedValue([])
    listCenterGateways.mockReset().mockResolvedValue([])
  })

  it('muestra el error de la API y lo lleva a la vista', async () => {
    // El botón de guardar está al final del formulario y el aviso, arriba.
    const scrollIntoView = vi.fn()
    Element.prototype.scrollIntoView = scrollIntoView
    const detailMsg = 'La IP del gateway (192.168.88.1) no está en la subred 192.168.90.0/24'
    updateMockup.mockRejectedValue({ response: { data: { detail: detailMsg } } })

    const wrapper = await mountPage()
    await flushPromises()
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    const alert = wrapper.find('.alert')
    expect(alert.text()).toBe(detailMsg)
    expect(alert.attributes('role')).toBe('alert')
    expect(scrollIntoView).toHaveBeenCalledTimes(1)
  })
})
