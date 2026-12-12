import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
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
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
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

let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(TeacherMockupManagement, { global: { plugins: [i18n, query.plugin] } })
}

describe('TeacherMockupManagement', () => {
  beforeEach(() => {
    vi.mocked(api.listManagedMockups).mockResolvedValue([mockup(1)])
  })
  afterEach(() => vi.clearAllMocks())

  it('muestra el estado del gateway y de los equipos de cada maqueta', async () => {
    const wrapper = render()
    await flushPromises()
    expect(wrapper.text()).toContain('PLC')
    expect(wrapper.text()).toContain('1 de 2 equipos responden')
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
    expect(wrapper.text()).toContain('No tienes maquetas todavía')
  })
})
