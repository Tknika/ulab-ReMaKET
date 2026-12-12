import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import TeacherGatewaysManagement from '@/components/TeacherGatewaysManagement.vue'
import type { CenterGateway } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

vi.mock('@/api/gateways', () => ({
  listCenterGateways: vi.fn(),
  assignCenterGateway: vi.fn(),
}))
vi.mock('@/api/mockups', () => ({
  listManagedMockups: vi.fn().mockResolvedValue([
    { id: 'm1', translations: [{ language: 'ES', name: 'PLC' }], gateway: { id: 'g1' } },
    { id: 'm2', translations: [{ language: 'ES', name: 'Robot' }], gateway: null },
    { id: 'm3', translations: [{ language: 'ES', name: 'Cámara' }], gateway: { id: 'otro' } },
  ]),
}))
vi.mock('@/composables/useLocale', async () => {
  const { ref } = await import('vue')
  return { useLocale: () => ({ currentLocale: ref('es') }) }
})

import * as api from '@/api/gateways'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const base = { tunnel: 'UP', last_seen_at: null, tunnel_handshake_at: null, devices_up: 0, devices_total: 0 } as const
const GATEWAYS: CenterGateway[] = [
  { ...base, id: 'g1', name: 'hex-01', connection: 'ONLINE', mockup_id: 'm1', mockup_name: 'PLC', devices_up: 1, devices_total: 2 },
  { ...base, id: 'g2', name: 'hex-02', connection: 'OFFLINE', tunnel: 'UNKNOWN', mockup_id: null, mockup_name: null },
]

// Caché de datos nueva en cada montaje.
let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(TeacherGatewaysManagement, { global: { plugins: [i18n, query.plugin] }, attachTo: document.body })
}

describe('TeacherGatewaysManagement', () => {
  beforeEach(() => {
    vi.mocked(api.listCenterGateways).mockResolvedValue(GATEWAYS)
  })
  afterEach(() => {
    vi.clearAllMocks()
    document.body.innerHTML = ''
  })

  it('la última señal solo se muestra sin conexión', async () => {
    const seen = { last_seen_at: '2030-01-01T09:45:00Z' }
    vi.mocked(api.listCenterGateways).mockResolvedValue(GATEWAYS.map((g) => ({ ...g, ...seen })))
    const wrapper = render()
    await flushPromises()
    const [online, offline] = wrapper.findAll('tbody tr').map((r) => r.text())
    expect(online).not.toContain('Última señal')
    expect(offline).toContain('Última señal: 1/1/30, 10:45')
  })

  it('indica en un solo estado si funciona, y si cada gateway está asignado', async () => {
    const wrapper = render()
    await flushPromises()
    const [first, second] = wrapper.findAll('tbody tr').map((r) => r.text())
    expect(first).toContain('Funcionando')
    expect(first).toContain('Asignado a')
    expect(first).toContain('PLC')
    expect(first).toContain('1 de 2 equipos responden')
    expect(second).toContain('Sin conexión')
    expect(second).toContain('Sin asignar')
  })

  it('al configurar ofrece solo las maquetas libres y la actual, y guarda', async () => {
    vi.mocked(api.assignCenterGateway).mockResolvedValue(GATEWAYS[0])
    const wrapper = render()
    await flushPromises()

    await wrapper.findAll('tbody button')[0].trigger('click')
    await flushPromises()
    const select = document.body.querySelector('#gw-mockup') as HTMLSelectElement
    const options = [...select.options].map((o) => o.textContent?.trim())
    expect(options).toEqual(['Sin asignar', 'PLC', 'Robot'])

    select.value = 'm2'
    select.dispatchEvent(new Event('change'))
    document.body.querySelector('form')!.dispatchEvent(new Event('submit'))
    await flushPromises()
    expect(api.assignCenterGateway).toHaveBeenCalledWith('g1', 'm2')
    expect(wrapper.text()).toContain('Asignación guardada')
  })

  it('se actualiza sola cuando el servidor avisa de un cambio en un gateway', async () => {
    render()
    await flushPromises()
    expect(api.listCenterGateways).toHaveBeenCalledTimes(1)
    await applyServerEvent(query.client, { type: 'gateway.changed', gateway_id: 'g1' })
    await flushPromises()
    expect(api.listCenterGateways).toHaveBeenCalledTimes(2)
  })
})
