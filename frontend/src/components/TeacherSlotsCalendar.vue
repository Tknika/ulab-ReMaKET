<template>
  <div class="calendar-shell">
    <!-- Month nav -->
    <div class="flex items-center justify-between mb-4">
      <button class="btn-icon" type="button" @click="prevMonth">
        <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
        </svg>
      </button>
      <span class="font-bold" style="font-family: var(--font-display)">{{ monthLabel }}</span>
      <button class="btn-icon" type="button" @click="nextMonth">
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
      <div v-for="n in firstDayOffset" :key="'pad-' + n" />

      <div
        v-for="day in daysInMonth"
        :key="day"
        class="teacher-day-cell"
        @mouseenter="hoveredDay = day"
        @mouseleave="hoveredDay = null"
      >
        <button
          type="button"
          class="calendar-day w-full"
          :class="{
            'calendar-day--today': isToday(day),
            'calendar-day--free': !isToday(day) && statusOfDay(day) === 'free',
            'calendar-day--partial': !isToday(day) && statusOfDay(day) === 'partial',
            'calendar-day--full': !isToday(day) && statusOfDay(day) === 'full',
          }"
          @click="toggleDay(day)"
        >
          <span class="text-sm">{{ day }}</span>
        </button>

        <!-- Popover: hover o día seleccionado -->
        <div
          v-if="(hoveredDay === day || selectedDay === day) && slotsOfDay(day).length > 0"
          class="slot-popover"
        >
          <div class="text-xs font-semibold mb-1" style="color: var(--muted)">
            {{ dayLabel(day) }}
          </div>
          <div
            v-for="slot in slotsOfDay(day)"
            :key="slot.id"
            class="slot-popover-item"
          >
            <div>
              <div class="text-sm font-medium">{{ formatTime(slot.starts_at) }} – {{ formatTime(slot.ends_at) }}</div>
              <div class="text-xs" style="color: var(--muted)">
                {{ slot.reservations_count }} / {{ slot.capacity }} {{ t('slots.capacity').toLowerCase() }}
              </div>
              <div class="text-xs mt-1" style="color: var(--muted)">
                <span class="font-semibold">{{ t('slots.allowed_centers') }}:</span>
                <template v-if="slot.allowed_centers?.length">
                  {{ slot.allowed_centers.map((c) => c.name).join(', ') }}
                </template>
                <template v-else>{{ t('slots.all_open') }}</template>
              </div>
            </div>
            <div class="shrink-0">
              <span v-if="slot.is_cancelled" class="tag text-xs">{{ t('slots.cancelled') }}</span>
              <button
                v-else
                type="button"
                class="button-secondary text-xs px-2 py-1"
                :disabled="disabled"
                @click.stop="emit('cancel-slot', slot.id)"
              >
                {{ t('slots.cancel') }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { PublicAvailabilitySlot } from '@/types'
import { formatMadridTime } from '@/utils/datetime'
import { useCalendarMonth } from '@/composables/useCalendarMonth'

const props = defineProps<{
  slots: PublicAvailabilitySlot[]
  disabled?: boolean
}>()

const emit = defineEmits<{
  (e: 'cancel-slot', slotId: string): void
}>()

const { t, locale } = useI18n()

const hoveredDay = ref<number | null>(null)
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
  hoveredDay.value = null
  selectedDay.value = null
})

function toggleDay(day: number) {
  selectedDay.value = selectedDay.value === day ? null : day
}

function slotsOfDay(day: number) {
  return slotsForDay(props.slots, day)
}

function statusOfDay(day: number) {
  return dayStatus(props.slots, day)
}

function formatTime(iso: string) {
  return formatMadridTime(iso, locale.value)
}
</script>
