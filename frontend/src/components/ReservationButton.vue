<template>
  <button
    class="button-primary"
    :disabled="loading || slot.is_cancelled || isFull || alreadyReserved || restricted"
    @click="showConfirm = true"
  >
    <span v-if="loading" class="inline-block w-4 h-4 border-2 border-white border-r-transparent rounded-full animate-spin" />
    <span v-else-if="alreadyReserved">{{ t('mockup_detail.already_reserved') }}</span>
    <span v-else-if="isFull">{{ t('mockup_detail.slot_full') }}</span>
    <span v-else-if="restricted">{{ t('mockup_detail.center_not_allowed') }}</span>
    <span v-else>{{ t('mockup_detail.reserve') }}</span>
  </button>

  <!-- Modal de confirmación -->
  <ModalShell
    v-if="showConfirm"
    :title="t('mockup_detail.confirm_title')"
    max-width="420px"
    @close="showConfirm = false"
  >
    <div class="stack" style="gap: 1rem">
      <p class="font-semibold" style="font-family: var(--font-display)">{{ mockupName }}</p>
      <table style="border-collapse: collapse; width: 100%">
        <tr>
          <td style="padding: 0.4rem 1rem 0.4rem 0; color: var(--muted); font-size: 0.875rem">
            {{ t('mockup_detail.confirm_start') }}
          </td>
          <td style="font-weight: 600">{{ formatSlotTime(slot.starts_at) }}</td>
        </tr>
        <tr>
          <td style="padding: 0.4rem 1rem 0.4rem 0; color: var(--muted); font-size: 0.875rem">
            {{ t('mockup_detail.confirm_end') }}
          </td>
          <td style="font-weight: 600">{{ formatSlotTime(slot.ends_at) }}</td>
        </tr>
      </table>
      <div class="flex gap-3 justify-end mt-2">
        <button class="button-secondary" :disabled="loading" @click="showConfirm = false">
          {{ t('common.cancel') }}
        </button>
        <button class="button-primary" :disabled="loading" @click="handleReserve">
          <span v-if="loading" class="inline-block w-4 h-4 border-2 border-white border-r-transparent rounded-full animate-spin" />
          <span v-else>{{ t('mockup_detail.confirm_action') }}</span>
        </button>
      </div>
    </div>
  </ModalShell>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { createReservation } from '@/api/reservations'
import { useAuth } from '@/composables/useAuth'
import type { PublicAvailabilitySlot, ReservationListItem } from '@/types'
import ModalShell from '@/components/ModalShell.vue'
import { formatMadridDateTime } from '@/utils/datetime'
import { apiErrorMessage } from '@/utils/apiError'

const props = defineProps<{
  slot: PublicAvailabilitySlot
  mockupName: string
  alreadyReserved?: boolean
}>()

const emit = defineEmits<{
  reserved: [reservation: ReservationListItem]
  error: [message: string]
}>()

const { t, locale } = useI18n()
const { user } = useAuth()
const loading = ref(false)
const showConfirm = ref(false)

const isFull = computed(() => props.slot.reservations_count >= props.slot.capacity)

/** El hueco está restringido a centros y el usuario no pertenece a ninguno. */
const restricted = computed(() => {
  const allowed = props.slot.allowed_centers ?? []
  if (allowed.length === 0) return false
  const centerId = user.value?.training_center_id ?? null
  return !allowed.some((c) => c.id === centerId)
})

function formatSlotTime(isoString: string) {
  return formatMadridDateTime(isoString, locale.value, {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

async function handleReserve() {
  loading.value = true
  try {
    const reservation = await createReservation({ slot_id: props.slot.id })
    showConfirm.value = false
    emit('reserved', reservation)
  } catch (e: unknown) {
    showConfirm.value = false
    emit('error', apiErrorMessage(e, t('common.error_generic')))
  } finally {
    loading.value = false
  }
}
</script>
