<template>
  <button
    class="button-danger text-sm px-4 py-2"
    :disabled="loading"
    @click="handleCancel"
  >
    <span v-if="loading" class="inline-block w-4 h-4 border-2 border-white border-r-transparent rounded-full animate-spin" />
    <span v-else>{{ t('reservations.cancel') }}</span>
  </button>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { cancelReservation } from '@/api/reservations'
import { apiErrorMessage } from '@/utils/apiError'

const props = defineProps<{
  reservationId: number
}>()

const emit = defineEmits<{
  cancelled: []
  error: [message: string]
}>()

const { t } = useI18n()
const loading = ref(false)

async function handleCancel() {
  if (!confirm(t('reservations.confirm_cancel'))) return
  loading.value = true
  try {
    await cancelReservation(props.reservationId)
    emit('cancelled')
  } catch (e: unknown) {
    emit('error', apiErrorMessage(e, t('common.error_generic')))
  } finally {
    loading.value = false
  }
}
</script>
