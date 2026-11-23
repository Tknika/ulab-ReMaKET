import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import MockupAvailabilityCalendar from '@/components/MockupAvailabilityCalendar.vue'
import type { PublicAvailabilitySlot } from '@/types'
import es from '@/i18n/locales/es.json'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

function slot(startsAt: string, reservations = 0): PublicAvailabilitySlot {
  return {
    id: startsAt, starts_at: startsAt, ends_at: startsAt, capacity: 1,
    is_cancelled: false, reservations_count: reservations, allowed_centers: [],
  }
}

function day(wrapper: ReturnType<typeof mount>, n: number) {
  return wrapper.findAll('.calendar-day').find((d) => d.text() === String(n))!
}

describe('MockupAvailabilityCalendar', () => {
  // «Hoy» es el 23 de noviembre de 2026 por la tarde (hora de Madrid).
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-23T20:00:00Z'))
  })
  afterEach(() => vi.useRealTimers())

  it('hoy muestra si tiene huecos libres, igual que el resto de días', () => {
    const wrapper = mount(MockupAvailabilityCalendar, {
      props: { slots: [slot('2026-11-23T21:19:00Z'), slot('2026-11-24T21:19:00Z')] },
      global: { plugins: [i18n] },
    })
    const today = day(wrapper, 23)
    expect(today.classes()).toContain('calendar-day--today')
    expect(today.classes()).toContain('calendar-day--free')
    expect(day(wrapper, 24).classes()).toContain('calendar-day--free')
  })

  it('hoy completo se ve completo', () => {
    const wrapper = mount(MockupAvailabilityCalendar, {
      props: { slots: [slot('2026-11-23T21:19:00Z', 1)] },
      global: { plugins: [i18n] },
    })
    expect(day(wrapper, 23).classes()).toContain('calendar-day--full')
  })
})
