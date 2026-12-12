import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import TeacherReservationsManagement from '@/components/TeacherReservationsManagement.vue'
import type { TeacherReservationListItem } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

vi.mock('@/api/reservations', () => ({
  getTeacherReservations: vi.fn(),
  teacherCancelReservation: vi.fn(),
}))

import * as api from '@/api/reservations'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const reservation = (id: string, student: string, accessFrom: string | null = null) =>
  ({
    id,
    status: 'CONFIRMED',
    cancellation_reason: null,
    created_at: '2030-01-01T08:00:00Z',
    mockup: { id: 'm1', name: 'PLC' },
    slot: { id: 's1', starts_at: '2030-01-02T09:00:00Z', ends_at: '2030-01-02T10:00:00Z' },
    student: { id: `u-${id}`, first_name: student, last_name: 'Ikaslea', email: `${id}@x.local`, training_center_name: null },
    vm: accessFrom ? { status: 'scheduled', access_from: accessFrom, access_until: null, access_url: null, error: null } : null,
  }) as unknown as TeacherReservationListItem

let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(TeacherReservationsManagement, { global: { plugins: [i18n, query.plugin] } })
}

describe('TeacherReservationsManagement', () => {
  beforeEach(() => vi.mocked(api.getTeacherReservations).mockResolvedValue([reservation('r1', 'Ane')]))
  afterEach(() => {
    vi.clearAllMocks()
    vi.useRealTimers()
  })

  it('muestra una reserva nueva cuando el servidor avisa', async () => {
    const wrapper = render()
    await flushPromises()
    expect(wrapper.text()).toContain('Ane')

    vi.mocked(api.getTeacherReservations).mockResolvedValue([reservation('r1', 'Ane'), reservation('r2', 'Jon')])
    await applyServerEvent(query.client, { type: 'reservation.changed', reservation_id: 'r2' })
    await flushPromises()
    expect(wrapper.text()).toContain('Jon')
  })

  it('vuelve a pedir la lista al abrirse el acceso a la máquina, sin temporizadores periódicos', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] })
    vi.setSystemTime(new Date('2030-01-02T08:00:00Z'))
    vi.mocked(api.getTeacherReservations).mockResolvedValue([reservation('r1', 'Ane', '2030-01-02T08:45:00Z')])
    render()
    await flushPromises()
    expect(api.getTeacherReservations).toHaveBeenCalledTimes(1)

    await vi.advanceTimersByTimeAsync(44 * 60_000)
    expect(api.getTeacherReservations).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(2 * 60_000)
    expect(api.getTeacherReservations).toHaveBeenCalledTimes(2)
  })
})
