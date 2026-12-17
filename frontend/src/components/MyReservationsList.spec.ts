import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import MyReservationsList from '@/components/MyReservationsList.vue'
import type { ReservationListItem } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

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

// Caché de datos nueva en cada montaje.
let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(MyReservationsList, {
    global: { plugins: [i18n, query.plugin], stubs: { CancelReservationButton: true, VmAccess: true } },
  })
}

describe('MyReservationsList', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(NOW)
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.clearAllMocks()
  })

  it('cuando el servidor avisa de un cambio en los equipos, los vuelve a consultar', async () => {
    vi.mocked(api.getMyReservations)
      .mockResolvedValueOnce([reservation(true)])
      .mockResolvedValue([reservation(false)])
    const wrapper = render()
    await flushPromises()
    expect(wrapper.text()).toContain('Responde')

    // Sin consultas periódicas: nada cambia con el tiempo.
    await vi.advanceTimersByTimeAsync(10 * 60_000)
    expect(api.getMyReservations).toHaveBeenCalledTimes(1)

    await applyServerEvent(query.client, { type: 'mockup.devices_changed', mockup_id: 'm1' })
    await flushPromises()
    expect(api.getMyReservations).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('No responde')
    wrapper.unmount()
  })

  it('a la hora de acceso vuelve a consultar una vez, para pasar a «empezará a prepararse»', async () => {
    const scheduled = {
      ...reservation(null),
      vm: { status: 'scheduled', access_from: '2030-01-01T10:30:00Z', access_url: null },
    } as unknown as ReservationListItem
    vi.mocked(api.getMyReservations)
      .mockResolvedValueOnce([scheduled])
      .mockResolvedValue([{ ...scheduled, vm: { status: 'queued', access_from: null, access_url: null } }])
    const wrapper = render()
    await flushPromises()

    await vi.advanceTimersByTimeAsync(19 * 60_000)
    expect(api.getMyReservations).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(2 * 60_000)
    expect(api.getMyReservations).toHaveBeenCalledTimes(2)
    // Ya no hay ninguna hora por llegar: no se programa nada más.
    await vi.advanceTimersByTimeAsync(60 * 60_000)
    expect(api.getMyReservations).toHaveBeenCalledTimes(2)
    wrapper.unmount()
  })

  it('de «empezará a prepararse» a «preparando» pasa con el aviso del worker, sin temporizadores', async () => {
    const queued = {
      ...reservation(null),
      vm: { status: 'queued', access_from: null, access_url: null },
    } as unknown as ReservationListItem
    vi.mocked(api.getMyReservations)
      .mockResolvedValueOnce([queued])
      .mockResolvedValue([{ ...queued, vm: { status: 'preparing', access_from: null, access_url: null } }])
    const wrapper = render()
    await flushPromises()

    // Con el worker caído no llega ningún aviso: la reserva se queda en «queued».
    await vi.advanceTimersByTimeAsync(60 * 60_000)
    expect(api.getMyReservations).toHaveBeenCalledTimes(1)

    await applyServerEvent(query.client, { type: 'reservation.changed', reservation_id: 'r1' })
    await flushPromises()
    expect(api.getMyReservations).toHaveBeenCalledTimes(2)
    wrapper.unmount()
  })

  it('al salir de la página no deja el aviso de la hora de acceso', async () => {
    const scheduled = {
      ...reservation(null),
      vm: { status: 'scheduled', access_from: '2030-01-01T10:30:00Z', access_url: null },
    } as unknown as ReservationListItem
    vi.mocked(api.getMyReservations).mockResolvedValue([scheduled])
    const wrapper = render()
    await flushPromises()
    const invalidate = vi.spyOn(query.client, 'invalidateQueries')
    wrapper.unmount()
    await vi.advanceTimersByTimeAsync(30 * 60_000)
    expect(invalidate).not.toHaveBeenCalled()
  })
})
