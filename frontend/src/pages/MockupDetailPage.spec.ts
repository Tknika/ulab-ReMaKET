import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, type PropType } from 'vue'
import { createRouter, createMemoryHistory } from 'vue-router'
import { createTestI18n } from '@/test-utils/i18n'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'
import MockupDetailPage from '@/pages/MockupDetailPage.vue'

const getPublicMockup = vi.fn()
const getMyReservations = vi.fn()

vi.mock('@/api/mockups', () => ({
  getPublicMockup: (...a: unknown[]) => getPublicMockup(...a),
  getTeachingResources: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/api/reservations', () => ({
  getMyReservations: (...a: unknown[]) => getMyReservations(...a),
  createReservation: vi.fn(),
}))
vi.mock('@/composables/useAuth', async () => {
  const { ref } = await import('vue')
  return {
    useAuth: () => ({
      isAuthenticated: ref(true),
      isStudent: ref(true),
      isTeacher: ref(false),
      user: ref({ id: 'u1', training_center_id: 'c1' }),
    }),
  }
})

const detail = {
  id: 'm1',
  slug: 'plc',
  translations: [{ language: 'ES', name: 'PLC', short_description: 's', description: 'd' }],
  training_center_name: 'Centro',
  images: [],
  materials: [],
  practices: [],
  examples: [],
  availability_slots: [],
}

const slot = {
  id: 's1',
  starts_at: '2030-01-10T09:00:00Z',
  ends_at: '2030-01-10T10:00:00Z',
  capacity: 2,
  is_cancelled: false,
  reservations_count: 1,
  allowed_centers: [],
}

const reservation = (status: string) => ({
  id: 'r1',
  status,
  cancellation_reason: null,
  created_at: '2030-01-01T00:00:00Z',
  mockup: { id: 'm1', slug: 'plc' },
  slot: { id: 's1', starts_at: slot.starts_at, ends_at: slot.ends_at },
  vm: null,
})

/** El calendario, sin elegir día: el botón de cada franja, directamente. */
const CalendarStub = defineComponent({
  props: { slots: { type: Array as PropType<{ id: string }[]>, required: true } },
  setup(props, { slots }) {
    return () => h('div', props.slots.map((s) => h('div', { key: s.id }, slots['slot-action']?.({ slotItem: s }))))
  },
})

let query = createTestQuery()

async function mountPage() {
  query = createTestQuery()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:locale/mockups/:slug', component: MockupDetailPage }],
  })
  await router.push('/es/mockups/plc')
  await router.isReady()
  return mount(MockupDetailPage, {
    global: { plugins: [router, createTestI18n(), query.plugin], stubs: { MockupAvailabilityCalendar: CalendarStub } },
  })
}

describe('MockupDetailPage', () => {
  beforeEach(() => {
    getPublicMockup.mockReset().mockResolvedValue(structuredClone(detail))
    getMyReservations.mockReset().mockResolvedValue([])
  })
  afterEach(() => vi.clearAllMocks())

  it('el calendario se recarga cuando cambian las franjas de esta maqueta, no de otras', async () => {
    const wrapper = await mountPage()
    await flushPromises()
    expect(wrapper.text()).toContain('PLC')
    expect(getPublicMockup).toHaveBeenCalledWith('plc')

    await applyServerEvent(query.client, { type: 'slots.changed', mockup_id: 'otra' })
    await flushPromises()
    expect(getPublicMockup).toHaveBeenCalledTimes(1)

    await applyServerEvent(query.client, { type: 'slots.changed', mockup_id: 'm1' })
    await flushPromises()
    expect(getPublicMockup).toHaveBeenCalledTimes(2)
  })

  it('«Ya reservado» sale de las reservas del usuario y sigue a sus cambios', async () => {
    getPublicMockup.mockResolvedValue({ ...structuredClone(detail), availability_slots: [slot] })
    // Reservada en otra visita: al abrir la ficha ya se ve.
    getMyReservations.mockResolvedValue([reservation('CONFIRMED')])
    const wrapper = await mountPage()
    await flushPromises()
    const button = () => wrapper.get('button')
    expect(button().text()).toBe('mockup_detail.already_reserved')
    expect(button().attributes('disabled')).toBeDefined()

    // El profesorado la anula: vuelve a poder reservarse, sin recargar.
    getMyReservations.mockResolvedValue([reservation('CANCELLED')])
    await applyServerEvent(query.client, { type: 'reservation.changed', reservation_id: 'r1' })
    await flushPromises()
    expect(button().text()).toBe('mockup_detail.reserve')
    expect(button().attributes('disabled')).toBeUndefined()
  })
})
