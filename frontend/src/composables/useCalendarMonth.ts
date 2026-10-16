import { computed, ref, type ComputedRef, type Ref } from 'vue'
import { toMadridDateStr } from '@/utils/datetime'

/** Elemento mínimo que el calendario necesita de un hueco. */
export interface CalendarSlot {
  starts_at: string
  capacity: number
  reservations_count: number
  is_cancelled: boolean
}

export type DayStatus = 'free' | 'partial' | 'full' | 'none'

export interface UseCalendarMonthOptions {
  /** Locale BCP-47 para los nombres de mes y días. `undefined` usa el del navegador. */
  locale: Ref<string> | ComputedRef<string>
}

export interface UseCalendarMonthReturn<T extends CalendarSlot = CalendarSlot> {
  year: Ref<number>
  month: Ref<number>
  monthLabel: ComputedRef<string>
  weekdays: ComputedRef<string[]>
  daysInMonth: ComputedRef<number>
  firstDayOffset: ComputedRef<number>
  isToday: (day: number) => boolean
  prevMonth: () => void
  nextMonth: () => void
  dayStr: (day: number) => string
  slotsForDay: (slots: T[], day: number) => T[]
  dayStatus: (slots: T[], day: number) => DayStatus
  dayLabel: (day: number) => string
}

/**
 * Lógica de rejilla mensual compartida por los calendarios.
 *
 * Centraliza el cálculo de días, el offset de la semana (empezando en lunes)
 * y el estado de ocupación de cada día. Al cambiar de mes ejecuta
 * `onMonthChange` (útil para limpiar la selección).
 */
export function useCalendarMonth<T extends CalendarSlot = CalendarSlot>(
  options: UseCalendarMonthOptions,
  onMonthChange?: () => void,
): UseCalendarMonthReturn<T> {
  const today = new Date()
  const year = ref(today.getFullYear())
  const month = ref(today.getMonth())

  const monthLabel = computed(() =>
    new Date(year.value, month.value, 1).toLocaleDateString(options.locale.value, {
      month: 'long',
      year: 'numeric',
    }),
  )

  const weekdays = computed(() => {
    const base = new Date(2024, 0, 1) // Lunes
    return Array.from({ length: 7 }, (_, i) => {
      const d = new Date(base)
      d.setDate(base.getDate() + i)
      return d.toLocaleDateString(options.locale.value, { weekday: 'short' })
    })
  })

  const daysInMonth = computed(() => new Date(year.value, month.value + 1, 0).getDate())

  const firstDayOffset = computed(() => {
    const d = new Date(year.value, month.value, 1).getDay()
    // Convertir de domingo=0 a lunes=0
    return (d + 6) % 7
  })

  function isToday(day: number): boolean {
    return (
      today.getDate() === day &&
      today.getMonth() === month.value &&
      today.getFullYear() === year.value
    )
  }

  function prevMonth(): void {
    if (month.value === 0) {
      month.value = 11
      year.value--
    } else {
      month.value--
    }
    onMonthChange?.()
  }

  function nextMonth(): void {
    if (month.value === 11) {
      month.value = 0
      year.value++
    } else {
      month.value++
    }
    onMonthChange?.()
  }

  function dayStr(day: number): string {
    return `${year.value}-${String(month.value + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`
  }

  function slotsForDay(slots: T[], day: number): T[] {
    const target = dayStr(day)
    return slots.filter((s) => toMadridDateStr(s.starts_at) === target)
  }

  function dayStatus(slots: T[], day: number): DayStatus {
    const date = new Date(year.value, month.value, day)
    const todayMidnight = new Date(today.getFullYear(), today.getMonth(), today.getDate())
    if (date < todayMidnight) return 'none'

    const active = slots.filter(
      (s) => toMadridDateStr(s.starts_at) === dayStr(day) && !s.is_cancelled,
    )
    if (active.length === 0) return 'none'
    const full = active.filter((s) => s.reservations_count >= s.capacity)
    if (full.length === active.length) return 'full'
    if (full.length > 0) return 'partial'
    return 'free'
  }

  function dayLabel(day: number): string {
    return new Date(year.value, month.value, day).toLocaleDateString(
      options.locale.value,
      { weekday: 'long', day: 'numeric', month: 'long' },
    )
  }

  return {
    year,
    month,
    monthLabel,
    weekdays,
    daysInMonth,
    firstDayOffset,
    isToday,
    prevMonth,
    nextMonth,
    dayStr,
    slotsForDay,
    dayStatus,
    dayLabel,
  }
}
