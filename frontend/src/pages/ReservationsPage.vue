<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('reservations.title') }}</h1>

      <LoadingSpinner v-if="loading" :size="36" />

      <div v-else-if="reservations.length > 0" class="management-grid">
        <div
          v-for="res in reservations"
          :key="res.id"
          class="panel flex items-start justify-between gap-4"
        >
          <div class="stack flex-1" style="gap: 0.25rem">
            <span class="font-bold" style="font-family: var(--font-display)">{{ res.mockup.name }}</span>
            <span class="text-sm" style="color: var(--muted)">
              {{ formatDateTime(res.slot.starts_at) }} – {{ formatTime(res.slot.ends_at) }}
            </span>
            <span
              class="text-xs font-semibold px-2 py-0.5 rounded-lg w-fit"
              :style="statusStyle(res.status)"
            >
              {{ t(`reservations.status_${res.status.toLowerCase()}`) }}
            </span>
            <p v-if="res.cancellation_reason" class="text-sm" style="color: var(--muted)">
              {{ t('reservations.reason') }}: {{ res.cancellation_reason }}
            </p>
            <MockupDevicesList v-if="res.status === 'CONFIRMED'" :devices="res.mockup.devices ?? []" class="mt-2" />
          </div>
          <div v-if="res.status === 'CONFIRMED'" class="flex flex-wrap items-center justify-end gap-3">
            <VmAccess :vm="res.vm" />
            <CancelReservationButton
              :reservation-id="res.id as unknown as number"
              @cancelled="reload"
              @error="error = $event"
            />
          </div>
        </div>
      </div>

      <div v-else class="panel text-center" style="color: var(--muted)">
        {{ t('reservations.empty') }}
      </div>

      <div v-if="error || loadError" class="alert">{{ error ?? loadError }}</div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { getMyReservations } from '@/api/reservations'
import { queryKeys } from '@/queries/keys'
import { useInvalidateAt } from '@/composables/useInvalidateAt'
import type { ReservationStatus } from '@/types'
import LoadingSpinner from '@/components/LoadingSpinner.vue'
import CancelReservationButton from '@/components/CancelReservationButton.vue'
import VmAccess from '@/components/VmAccess.vue'
import MockupDevicesList from '@/components/MockupDevicesList.vue'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridTime, formatMadridDateTime } from '@/utils/datetime'

const { t, locale } = useI18n()
const queryClient = useQueryClient()
const error = ref<string | null>(null)

const { data, isPending: loading, error: queryError } = useQuery({
  queryKey: queryKeys.myReservations,
  queryFn: getMyReservations,
})
const loadError = computed(() => (queryError.value ? apiErrorMessage(queryError.value, t('common.error_generic')) : null))
const reservations = computed(() => data.value ?? [])

function reload(): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: queryKeys.myReservations })
}

// Los cambios de la reserva y de su máquina llegan como eventos del servidor.
// Lo único que cambia solo con la hora es el paso de «se preparará a las…» a
// «empezará a prepararse» al llegar `access_from`: un único aviso a esa hora.
useInvalidateAt(() => reservations.value.map((r) => r.vm?.access_from), queryKeys.myReservations)

function formatDateTime(iso: string) {
  return formatMadridDateTime(iso, locale.value, { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function formatTime(iso: string) {
  return formatMadridTime(iso, locale.value)
}

function statusStyle(status: ReservationStatus) {
  const styles: Record<string, string> = {
    CONFIRMED: 'background: #dcfce7; color: #166534',
    CANCELLED: 'background: #fee2e2; color: #991b1b',
    PENDING: 'background: #fef9c3; color: #854d0e',
  }
  return styles[status] ?? ''
}
</script>
