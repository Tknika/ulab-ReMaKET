import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { type DOMWrapper, RouterLinkStub, flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import TeacherMockupManagement from '@/components/TeacherMockupManagement.vue'
import type { ManagedMockupSummary } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

vi.mock('@/api/mockups', () => ({
  listManagedMockups: vi.fn(),
  deleteMockup: vi.fn(),
}))
vi.mock('@/composables/useLocale', async () => {
  const { ref } = await import('vue')
  return { useLocale: () => ({ currentLocale: ref('es') }) }
})

import * as api from '@/api/mockups'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const gateway = {
  id: 'g1',
  name: 'hex-01',
  connection: 'ONLINE',
  tunnel: 'UP',
  last_seen_at: null,
  tunnel_handshake_at: null,
  devices_up: 1,
  devices_total: 2,
} as const
const mockup = (devicesUp: number) =>
  ({
    id: 'm1',
    slug: 'plc',
    translations: [{ language: 'ES', name: 'PLC', short_description: 'Siemens' }],
    is_published: true,
    gateway: { ...gateway, devices_up: devicesUp },
  }) as unknown as ManagedMockupSummary
const draft = {
  id: 'm2',
  slug: 'neumatica',
  translations: [{ language: 'ES', name: 'Banco neumático', short_description: '' }],
  is_published: false,
  gateway: null,
} as unknown as ManagedMockupSummary

let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(TeacherMockupManagement, {
    global: { plugins: [i18n, query.plugin], stubs: { RouterLink: RouterLinkStub } },
  })
}

describe('TeacherMockupManagement', () => {
  beforeEach(() => {
    vi.mocked(api.listManagedMockups).mockResolvedValue([mockup(1)])
  })
  afterEach(() => vi.clearAllMocks())

  it('muestra el estado del gateway y de los equipos de cada maqueta', async () => {
    const wrapper = render()
    await flushPromises()
    expect(wrapper.text()).toContain('De tu centro')
    expect(wrapper.text()).toContain('PLC')
    expect(wrapper.text()).toContain('1 de 2 equipos responden')
  })

  it('incluye los borradores, con sus acciones, y dice cuándo no tienen gateway', async () => {
    vi.mocked(api.listManagedMockups).mockResolvedValue([mockup(1), draft])
    const wrapper = render()
    await flushPromises()
    const cards = wrapper.findAll('[data-test="own-mockup"]')
    expect(cards).toHaveLength(2)
    expect(cards[1].text()).toContain('Banco neumático')
    expect(cards[1].text()).toContain('Borrador')
    expect(cards[1].text()).toContain('Sin gateway')
    const links = (card: DOMWrapper<Element>) =>
      card.findAllComponents(RouterLinkStub).map((link: { props: (key: string) => unknown }) => link.props('to'))
    expect(links(cards[1])).toEqual(['/es/teacher/mockups/m2/edit', '/es/teacher/mockups/m2/slots'])
    // Solo las publicadas tienen ficha en el catálogo.
    expect(links(cards[0])).toContain('/es/mockups/plc')
  })

  it('enlaza a los gateways del centro y a crear una maqueta', async () => {
    const wrapper = render()
    await flushPromises()
    const targets = wrapper.findAllComponents(RouterLinkStub).map((l) => l.props('to'))
    expect(targets).toContain('/es/teacher/gateways')
    expect(wrapper.get('[data-test="new-mockup"]').getComponent(RouterLinkStub).props('to')).toBe(
      '/es/teacher/mockups/new',
    )
  })

  it('sin maquetas en el centro, muestra el mensaje vacío con «+ Nueva maqueta»', async () => {
    vi.mocked(api.listManagedMockups).mockResolvedValue([])
    const wrapper = render()
    await flushPromises()
    expect(wrapper.text()).toContain('Tu centro todavía no tiene maquetas')
    const create = wrapper.findAll('[data-test="new-mockup"]')
    expect(create).toHaveLength(1)
    expect(create[0].text()).toContain('Nueva maqueta')
  })

  it('se actualiza sola cuando cambian los equipos o el gateway', async () => {
    const wrapper = render()
    await flushPromises()

    vi.mocked(api.listManagedMockups).mockResolvedValue([mockup(2)])
    await applyServerEvent(query.client, { type: 'mockup.devices_changed', mockup_id: 'm1' })
    await flushPromises()
    expect(wrapper.text()).toContain('2 de 2 equipos responden')

    await applyServerEvent(query.client, { type: 'gateway.changed', gateway_id: 'g1' })
    await flushPromises()
    expect(api.listManagedMockups).toHaveBeenCalledTimes(3)
  })

  it('al borrar una maqueta recarga la lista', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    vi.mocked(api.deleteMockup).mockResolvedValue(undefined)
    const wrapper = render()
    await flushPromises()
    vi.mocked(api.listManagedMockups).mockResolvedValue([])
    await wrapper.get('.btn-icon--danger').trigger('click')
    await flushPromises()
    expect(api.deleteMockup).toHaveBeenCalledWith('m1')
    expect(wrapper.text()).toContain('Tu centro todavía no tiene maquetas')
  })
})
