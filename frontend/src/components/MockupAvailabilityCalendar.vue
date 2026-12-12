<template>
  <div class="calendar-shell">
    <!-- Header: month nav -->
    <div class="flex items-center justify-between mb-4">
      <button class="btn-icon" @click="prevMonth">
        <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
        </svg>
      </button>
      <span class="font-bold" style="font-family: var(--font-display)">
        {{ monthLabel }}
      </span>
      <button class="btn-icon" @click="nextMonth">
        <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
        </svg>
      </button>
    </div>

    <!-- Weekday headers -->
    <div class="calendar-grid mb-1">
      <div
        v-for="wd in weekdays"
        :key="wd"
        class="text-xs font-semibold text-center pb-1"
        style="color: var(--muted)"
      >
        {{ wd }}
      </div>
    </div>

    <!-- Days grid -->
    <div class="calendar-grid">
      <!-- Padding cells -->
      <div v-for="n in firstDayOffset" :key="'pad-' + n" />
      <!-- Day cells -->
      <button
        v-for="day in daysInMonth"
        :key="day"
        class="calendar-day"
        :class="{
          'calendar-day--today': isToday(day),
          'calendar-day--selected': selectedDay === day,
          'calendar-day--free': selectedDay !== day && statusOfDay(day) === 'free',
          'calendar-day--partial': selectedDay !== day && statusOfDay(day) === 'partial',
          'calendar-day--full': statusOfDay(day) === 'full',
        }"
        :disabled="statusOfDay(day) === 'full'"
        @click="selectedDay = day"
      >
        <span class="text-sm">{{ day }}</span>
      </button>
    </div>

    <!-- Selected day slots -->
    <div v-if="selectedDay" class="mt-4 stack">
      <h4 class="font-semibold" style="font-family: var(--font-display)">
        {{ selectedDayLabel }}
      </h4>
      <div
        v-for="slot in slotsForSelectedDay"
        :key="slot.id"
        class="flex items-center justify-between p-3 rounded-xl"
        :style="slot.is_cancelled
          ? 'background: var(--line); opacity: 0.6'
          : 'background: var(--surface)'"
      >
        <div class="text-sm">
          <span class="font-medium">{{ formatTime(slot.starts_at) }} – {{ formatTime(slot.ends_at) }}</span>
          <span class="ml-2" style="color: var(--muted)">
            {{ t('slots.free_places', { free: freePlaces(slot), capacity: slot.capacity }) }}
          </span>
        </div>
        <span v-if="slot.is_cancelled" class="tag text-xs">{{ t('slots.cancelled') }}</span>
        <slot name="slot-action" :slot-item="slot" />
      </div>
      <p v-if="slotsForSelectedDay.length === 0" class="text-sm" style="color: var(--muted)">
        {{ t('slots.no_slots') }}
      </p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { PublicAvailabilitySlot } from '@/types'
import { formatMadridTime } from '@/utils/datetime'
import { useCalendarMonth } from '@/composables/useCalendarMonth'

const props = defineProps<{
  slots: PublicAvailabilitySlot[]
}>()

const { t, locale } = useI18n()

const selectedDay = ref<number | null>(null)

const {
  monthLabel,
  weekdays,
  daysInMonth,
  firstDayOffset,
  isToday,
  prevMonth,
  nextMonth,
  slotsForDay,
  dayStatus,
  dayLabel,
} = useCalendarMonth<PublicAvailabilitySlot>({ locale }, () => {
  selectedDay.value = null
})

function statusOfDay(day: number) {
  return dayStatus(props.slots, day)
}

const slotsForSelectedDay = computed(() => {
  if (!selectedDay.value) return []
  return slotsForDay(props.slots, selectedDay.value)
})

const selectedDayLabel = computed(() => {
  if (!selectedDay.value) return ''
  return dayLabel(selectedDay.value)
})

/** Plazas que quedan: se actualizan solas cuando alguien reserva o anula. */
function freePlaces(slot: PublicAvailabilitySlot): number {
  return Math.max(0, slot.capacity - slot.reservations_count)
}

function formatTime(isoString: string) {
  return formatMadridTime(isoString, locale.value)
}
</script>
