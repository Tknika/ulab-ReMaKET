<template>
  <LoadingSpinner v-if="loading" :size="24" />
  <div v-else-if="error" class="alert">{{ error }}</div>
  <ol v-else class="text-sm font-mono stack" style="gap: 0.25rem; max-height: 20rem; overflow: auto" data-test="requests">
    <li v-for="(r, i) in requests" :key="i" class="flex gap-3">
      <span class="whitespace-nowrap" style="color: var(--muted)">{{ fmt(r.at) }}</span>
      <span class="font-semibold" style="min-width: 4rem">{{ r.method }}</span>
      <span class="break-all">{{ r.path }}</span>
    </li>
  </ol>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery } from '@tanstack/vue-query'
import { listImpersonationRequests } from '@/api/impersonations'
import { queryKeys } from '@/queries/keys'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridDateTime } from '@/utils/datetime'
import LoadingSpinner from './LoadingSpinner.vue'

const props = defineProps<{ sessionId: string }>()
const { t, locale } = useI18n()

const { data, isPending: loading, error: loadError } = useQuery({
  queryKey: computed(() => queryKeys.impersonationRequests(props.sessionId)),
  queryFn: () => listImpersonationRequests(props.sessionId),
})
const requests = computed(() => data.value ?? [])
const error = computed(() => (loadError.value ? apiErrorMessage(loadError.value, t('common.error_generic')) : null))

function fmt(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { timeStyle: 'medium' })
}
</script>
