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
              @cancelled="load"
              @error="error = $event"
            />
          </div>
        </div>
      </div>

      <div v-else class="panel text-center" style="color: var(--muted)">
        {{ t('reservations.empty') }}
      </div>

      <div v-if="error" class="alert">{{ error }}</div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { useI18n } from 'vue-i18n'
import { getMyReservations } from '@/api/reservations'
import type { ReservationListItem, ReservationStatus } from '@/types'
import LoadingSpinner from '@/components/LoadingSpinner.vue'
import CancelReservationButton from '@/components/CancelReservationButton.vue'
import VmAccess from '@/components/VmAccess.vue'
import MockupDevicesList from '@/components/MockupDevicesList.vue'
import { formatMadridTime, formatMadridDateTime } from '@/utils/datetime'

const { t, locale } = useI18n()
const reservations = ref<ReservationListItem[]>([])
const loading = ref(false)
const error = ref<string | null>(null)

async function load() {
  loading.value = true
  try {
    reservations.value = await getMyReservations()
  } finally {
    loading.value = false
  }
}

// Mientras una máquina se prepara o está a punto de abrirse, se refresca el
// listado cada pocos segundos para que el botón de acceso aparezca sin
// recargar la página. Con la máquina ya lista, más despacio, para que el estado
// de los equipos de la maqueta siga al día (el gateway lo comprueba cada
// minuto). (Pendiente: avisos del servidor en tiempo real.)
const REFRESH_MS = 5_000
const DEVICES_REFRESH_MS = 30_000
const SOON_MS = 20 * 60_000
let timer: ReturnType<typeof setInterval> | undefined
let unmounted = false
let lastFetch = 0

function machineComingSoon(): boolean {
  return reservations.value.some((r) => {
    const vm = r.vm
    if (!vm || r.status !== 'CONFIRMED') return false
    if (vm.status === 'preparing' || vm.status === 'waiting') return true
    return vm.status === 'scheduled' && !!vm.access_from && Date.parse(vm.access_from) - Date.now() < SOON_MS
  })
}

function sessionWithDevices(): boolean {
  return reservations.value.some(
    (r) => r.status === 'CONFIRMED' && r.vm?.status === 'ready' && (r.mockup.devices?.length ?? 0) > 0,
  )
}

async function refresh() {
  const devicesDue = sessionWithDevices() && Date.now() - lastFetch >= DEVICES_REFRESH_MS
  if (!machineComingSoon() && !devicesDue) return
  try {
    lastFetch = Date.now()
    reservations.value = await getMyReservations()
  } catch {
    // Silencioso: se reintentará en la siguiente vuelta.
  }
}

onMounted(async () => {
  lastFetch = Date.now()
  await load()
  // Se puede salir de la página durante la primera carga.
  if (unmounted) return
  timer = setInterval(refresh, REFRESH_MS)
})
onBeforeUnmount(() => {
  unmounted = true
  clearInterval(timer)
})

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
