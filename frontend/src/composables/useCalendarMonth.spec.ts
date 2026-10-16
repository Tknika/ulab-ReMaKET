import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { useCalendarMonth, type CalendarSlot } from '@/composables/useCalendarMonth'
import { buildMadridIsoDateTime } from '@/utils/datetime'

function slot(overrides: Partial<CalendarSlot> = {}): CalendarSlot {
  return {
    starts_at: buildMadridIsoDateTime('2030-06-15', '10:00'),
    capacity: 1,
    reservations_count: 0,
    is_cancelled: false,
    ...overrides,
  }
}

function setup(onMonthChange?: () => void) {
  return useCalendarMonth({ locale: ref('es-ES') }, onMonthChange)
}

describe('useCalendarMonth', () => {
  it('arranca en el mes y año actuales', () => {
    const cal = setup()
    const now = new Date()
    expect(cal.year.value).toBe(now.getFullYear())
    expect(cal.month.value).toBe(now.getMonth())
  })

  it('calcula los días del mes', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 1 // febrero
    expect(cal.daysInMonth.value).toBe(28)
  })

  it('tiene en cuenta los años bisiestos', () => {
    const cal = setup()
    cal.year.value = 2032
    cal.month.value = 1
    expect(cal.daysInMonth.value).toBe(29)
  })

  it('devuelve 7 nombres de día', () => {
    const cal = setup()
    expect(cal.weekdays.value).toHaveLength(7)
  })

  it('el offset de la semana empieza en lunes', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 5 // 1 de junio de 2030 es sábado
    // sábado -> índice 5 (lunes=0)
    expect(cal.firstDayOffset.value).toBe(5)
  })

  it('el offset es 0 cuando el día 1 es lunes', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 3 // 1 de abril de 2030 es lunes
    expect(cal.firstDayOffset.value).toBe(0)
  })

  it('prevMonth retrocede y cruza el año', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 0
    cal.prevMonth()
    expect(cal.month.value).toBe(11)
    expect(cal.year.value).toBe(2029)
  })

  it('nextMonth avanza y cruza el año', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 11
    cal.nextMonth()
    expect(cal.month.value).toBe(0)
    expect(cal.year.value).toBe(2031)
  })

  it('invoca onMonthChange al navegar', () => {
    const onMonthChange = vi.fn()
    const cal = setup(onMonthChange)
    cal.nextMonth()
    cal.prevMonth()
    expect(onMonthChange).toHaveBeenCalledTimes(2)
  })

  it('dayStr produce el formato YYYY-MM-DD con ceros a la izquierda', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 0
    expect(cal.dayStr(5)).toBe('2030-01-05')
  })

  it('slotsForDay filtra por día en horario de Madrid', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 5
    const slots = [
      slot({ starts_at: buildMadridIsoDateTime('2030-06-15', '10:00') }),
      slot({ starts_at: buildMadridIsoDateTime('2030-06-16', '10:00') }),
    ]
    expect(cal.slotsForDay(slots, 15)).toHaveLength(1)
    expect(cal.slotsForDay(slots, 16)).toHaveLength(1)
    expect(cal.slotsForDay(slots, 17)).toHaveLength(0)
  })

  it('dayStatus devuelve none para días pasados', () => {
    const cal = setup()
    cal.year.value = 2020
    cal.month.value = 0
    expect(cal.dayStatus([], 15)).toBe('none')
  })

  it('dayStatus devuelve none sin slots', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 5
    expect(cal.dayStatus([], 15)).toBe('none')
  })

  it('dayStatus devuelve free con huecos libres', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 5
    const slots = [slot({ capacity: 2, reservations_count: 0 })]
    expect(cal.dayStatus(slots, 15)).toBe('free')
  })

  it('dayStatus devuelve full cuando todos los huecos están llenos', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 5
    const slots = [slot({ capacity: 1, reservations_count: 1 })]
    expect(cal.dayStatus(slots, 15)).toBe('full')
  })

  it('dayStatus devuelve partial con ocupación mixta', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 5
    const slots = [
      slot({ capacity: 1, reservations_count: 1 }),
      slot({ capacity: 2, reservations_count: 0 }),
    ]
    expect(cal.dayStatus(slots, 15)).toBe('partial')
  })

  it('dayStatus ignora los huecos cancelados', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 5
    const slots = [slot({ capacity: 1, reservations_count: 0, is_cancelled: true })]
    expect(cal.dayStatus(slots, 15)).toBe('none')
  })

  it('dayLabel incluye el día', () => {
    const cal = setup()
    cal.year.value = 2030
    cal.month.value = 5
    expect(cal.dayLabel(15)).toContain('15')
  })
})
