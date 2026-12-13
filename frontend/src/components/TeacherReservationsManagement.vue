<template>
  <div class="stack">
    <div class="flex items-center justify-between">
      <h2 class="font-bold text-xl" style="font-family: var(--font-display)">
        {{ t('teacher_reservations.title') }}
      </h2>
    </div>

    <div v-if="error" class="alert">{{ error }}</div>

    <LoadingSpinner v-if="loading" :size="32" />

    <div v-else-if="reservations.length === 0" class="panel text-center" style="color: var(--muted)">
      {{ t('teacher_reservations.empty') }}
    </div>

    <div v-else class="management-grid">
      <div
        v-for="res in reservations"
        :key="res.id"
        class="panel flex flex-col gap-3"
      >
        <!-- Header row: mockup name + status badge -->
        <div class="flex items-start justify-between gap-2 flex-wrap">
          <div>
            <p class="font-bold" style="font-family: var(--font-display)">{{ res.mockup.name }}</p>
            <p class="text-sm" style="color: var(--muted)">
              {{ formatDate(res.slot.starts_at) }} — {{ formatTime(res.slot.ends_at) }}
            </p>
          </div>
          <span
            class="text-xs font-semibold px-2 py-1 rounded-lg shrink-0"
            :style="statusStyle(res.status)"
          >
            {{ t(`reservations.status_${res.status.toLowerCase()}`) }}
          </span>
        </div>

        <!-- Student info -->
        <div class="text-sm flex flex-col gap-0.5">
          <span class="font-medium">{{ res.student.first_name }} {{ res.student.last_name }}</span>
          <span style="color: var(--muted)">{{ res.student.email }}</span>
          <span v-if="res.student.training_center_name" style="color: var(--muted)">
            {{ res.student.training_center_name }}
          </span>
        </div>

        <!-- Cancellation reason (if already cancelled) -->
        <div v-if="res.status === 'CANCELLED' && res.cancellation_reason" class="text-sm px-3 py-2 rounded-lg" style="background: #fee2e2; color: #991b1b">
          {{ res.cancellation_reason }}
        </div>

        <!-- Machine access (to help the student) + cancel button -->
        <div v-if="res.status !== 'CANCELLED'" class="flex flex-wrap items-center justify-end gap-3">
          <VmAccess :vm="res.vm" for-teacher />
          <button
            class="button-danger text-xs px-3 py-1.5"
            @click="openCancelModal(res)"
          >
            {{ t('teacher_reservations.cancel') }}
          </button>
        </div>
      </div>
    </div>

    <!-- Cancel confirmation modal -->
    <ModalShell
      v-if="cancelTarget"
      :title="t('teacher_reservations.cancel_title')"
      max-width="32rem"
      @close="cancelTarget = null"
    >
      <form class="stack" @submit.prevent="confirmCancel">
        <p class="text-sm" style="color: var(--muted)">
          {{ t('teacher_reservations.cancel_desc', {
            student: `${cancelTarget.student.first_name} ${cancelTarget.student.last_name}`,
            mockup: cancelTarget.mockup.name,
            date: formatDate(cancelTarget.slot.starts_at)
          }) }}
        </p>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">
            {{ t('teacher_reservations.reason') }}
          </label>
          <textarea v-model="cancelReason" class="field" rows="3" required />
        </div>
        <div v-if="cancelError" class="alert">{{ cancelError }}</div>
        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary text-sm" @click="cancelTarget = null">
            {{ t('common.cancel') }}
          </button>
          <button type="submit" class="button-danger text-sm" :disabled="cancelling">
            {{ cancelling ? t('common.saving') : t('teacher_reservations.confirm_cancel') }}
          </button>
        </div>
      </form>
    </ModalShell>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import type { TeacherReservationListItem, ReservationStatus } from '@/types'
import { getTeacherReservations, teacherCancelReservation } from '@/api/reservations'
import { queryKeys } from '@/queries/keys'
import { useInvalidateAt } from '@/composables/useInvalidateAt'
import VmAccess from './VmAccess.vue'
import LoadingSpinner from '@/components/LoadingSpinner.vue'
import ModalShell from '@/components/ModalShell.vue'
import { formatMadridTime, formatMadridDateTime } from '@/utils/datetime'
import { apiErrorMessage } from '@/utils/apiError'

const { t } = useI18n()

// Las reservas nuevas, las anuladas y el estado de cada máquina llegan con los
// avisos del servidor.
const queryClient = useQueryClient()
const { data, isPending: loading, error: queryError } = useQuery({
  queryKey: queryKeys.centerReservations,
  queryFn: () => getTeacherReservations(),
})
const reservations = computed<TeacherReservationListItem[]>(() => data.value ?? [])
const error = computed(() => (queryError.value ? apiErrorMessage(queryError.value, t('common.error_generic')) : ''))
// Lo único que cambia solo con la hora: la máquina pasa de «se preparará a
// las…» a «empezará a prepararse» al llegar `access_from`.
useInvalidateAt(() => reservations.value.map((r) => r.vm?.access_from), queryKeys.centerReservations)

const cancelTarget = ref<TeacherReservationListItem | null>(null)
const cancelReason = ref('')
const cancelError = ref('')
const cancelling = ref(false)

function formatDate(iso: string): string {
  return formatMadridDateTime(iso, undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  } as Intl.DateTimeFormatOptions)
}

function formatTime(iso: string): string {
  return formatMadridTime(iso)
}

function statusStyle(status: ReservationStatus): string {
  if (status === 'CONFIRMED') return 'background:#dcfce7;color:#166534'
  if (status === 'PENDING')   return 'background:#fef9c3;color:#854d0e'
  return 'background:#fee2e2;color:#991b1b'
}

function openCancelModal(res: TeacherReservationListItem): void {
  cancelTarget.value = res
  cancelReason.value = ''
  cancelError.value = ''
}

async function confirmCancel(): Promise<void> {
  if (!cancelTarget.value) return
  cancelling.value = true
  cancelError.value = ''
  try {
    await teacherCancelReservation(cancelTarget.value.id, cancelReason.value)
    cancelTarget.value = null
    await queryClient.invalidateQueries({ queryKey: queryKeys.centerReservations })
  } catch (e: unknown) {
    cancelError.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    cancelling.value = false
  }
}
</script>
