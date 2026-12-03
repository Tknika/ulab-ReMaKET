import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import ReservationsPage from '@/pages/ReservationsPage.vue'
import type { ReservationListItem } from '@/types'
import es from '@/i18n/locales/es.json'

vi.mock('@/api/reservations', () => ({ getMyReservations: vi.fn() }))

import * as api from '@/api/reservations'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })
const NOW = new Date('2030-01-01T10:10:00Z')

function reservation(reachable: boolean | null): ReservationListItem {
  return {
    id: 'r1',
    status: 'CONFIRMED',
    cancellation_reason: null,
    created_at: '2029-12-30T09:00:00Z',
    mockup: {
      id: 'm1',
      slug: 'plc',
      name: 'PLC',
      image_url: null,
      devices: [{ name: 'PLC S7-1200', address: '10.3.5.10', reachable }],
    },
    slot: { id: 's1', starts_at: '2030-01-01T10:00:00Z', ends_at: '2030-01-01T11:00:00Z' },
    vm: { status: 'ready', access_from: '2030-01-01T09:45:00Z', access_until: '2030-01-01T11:15:00Z', access_url: 'https://vdi.test/vw/x' },
  } as unknown as ReservationListItem
}

function render() {
  return mount(ReservationsPage, {
    global: { plugins: [i18n], stubs: { CancelReservationButton: true, VmAccess: true } },
  })
}

describe('ReservationsPage', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(NOW)
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.clearAllMocks()
  })

  it('con la máquina lista sigue actualizando el estado de los equipos', async () => {
    vi.mocked(api.getMyReservations)
      .mockResolvedValueOnce([reservation(true)])
      .mockResolvedValue([reservation(false)])
    const wrapper = render()
    await flushPromises()
    expect(wrapper.text()).toContain('Responde')

    // Sin consultas cada 5 s mientras dura la sesión: una cada 30 s.
    await vi.advanceTimersByTimeAsync(25_000)
    expect(api.getMyReservations).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(5_000)
    expect(api.getMyReservations).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('No responde')
    wrapper.unmount()
  })

  it('no deja un temporizador si se sale durante la primera carga', async () => {
    let finish!: (v: ReservationListItem[]) => void
    vi.mocked(api.getMyReservations).mockReturnValue(new Promise((r) => (finish = r)))
    const spy = vi.spyOn(globalThis, 'setInterval')
    const wrapper = render()
    wrapper.unmount()
    finish([reservation(true)])
    await flushPromises()
    expect(spy).not.toHaveBeenCalled()
  })
})
