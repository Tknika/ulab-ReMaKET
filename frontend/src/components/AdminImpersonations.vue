<template>
  <div class="stack">
    <p class="text-sm" style="color: var(--muted)">
      {{ t('impersonations.intro', { days: page?.retention_days ?? '…' }) }}
    </p>

    <form class="flex flex-wrap items-end gap-3" data-test="filters" @submit.prevent="applyFilters">
      <label class="field-row grow" style="min-width: 14rem">
        <span class="text-sm font-medium" style="color: var(--muted)">{{ t('impersonations.search') }}</span>
        <input v-model="draft.q" type="search" class="field" :placeholder="t('impersonations.search_placeholder')" />
      </label>
      <label class="field-row">
        <span class="text-sm font-medium" style="color: var(--muted)">{{ t('common.from') }}</span>
        <input v-model="draft.date_from" type="date" class="field" />
      </label>
      <label class="field-row">
        <span class="text-sm font-medium" style="color: var(--muted)">{{ t('common.to') }}</span>
        <input v-model="draft.date_to" type="date" class="field" />
      </label>
      <button type="submit" class="button-primary text-sm">{{ t('common.filter') }}</button>
      <button v-if="hasFilters" type="button" class="link-button text-sm" @click="clearFilters">
        {{ t('impersonations.clear') }}
      </button>
    </form>

    <div v-if="error" class="alert">{{ error }}</div>

    <LoadingSpinner v-if="loading" :size="32" />

    <template v-else-if="page">
      <p v-if="page.items.length === 0" class="text-sm" style="color: var(--muted)" data-test="empty">
        {{ hasFilters ? t('impersonations.empty_filtered') : t('impersonations.empty') }}
      </p>

      <div v-else class="panel" style="padding: 0; overflow-x: auto">
        <table class="data-table">
          <thead>
            <tr>
              <th>{{ t('impersonations.started') }}</th>
              <th>{{ t('impersonations.actor') }}</th>
              <th>{{ t('impersonations.user') }}</th>
              <th>{{ t('impersonations.scope') }}</th>
              <th>{{ t('common.status') }}</th>
              <th>{{ t('impersonations.requests') }}</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="s in page.items" :key="s.id">
              <tr data-test="session">
                <td class="whitespace-nowrap">{{ fmt(s.started_at) }}</td>
                <td>
                  <div>{{ s.actor_email }}</div>
                  <span class="tag">{{ t(`users.role_${s.actor_role.toLowerCase()}`) }}</span>
                </td>
                <td>
                  <div>{{ s.user_email }}</div>
                  <span class="tag">{{ t(`users.role_${s.user_role.toLowerCase()}`) }}</span>
                </td>
                <td>
                  <span class="badge" :class="s.read_only ? 'badge--ok' : 'badge--warn'">
                    {{ s.read_only ? t('impersonations.scope_read') : t('impersonations.scope_full') }}
                  </span>
                </td>
                <td class="text-sm">{{ statusText(s) }}</td>
                <td class="whitespace-nowrap">
                  {{ s.request_count }}
                  <button
                    v-if="s.request_count > 0"
                    type="button"
                    class="link-button text-xs ml-2"
                    :aria-expanded="open === s.id"
                    @click="open = open === s.id ? null : s.id"
                  >
                    {{ open === s.id ? t('impersonations.hide_requests') : t('impersonations.show_requests') }}
                  </button>
                </td>
              </tr>
              <tr v-if="open === s.id">
                <td colspan="6">
                  <ImpersonationRequests :session-id="s.id" />
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>

      <nav v-if="page.total > page.limit" class="flex items-center gap-3 text-sm" data-test="pager">
        <button type="button" class="button-secondary text-sm" :disabled="offset === 0" @click="offset -= PAGE_SIZE">
          {{ t('impersonations.previous') }}
        </button>
        <span>{{ t('impersonations.range', { from: offset + 1, to: offset + page.items.length, total: page.total }) }}</span>
        <button
          type="button"
          class="button-secondary text-sm"
          :disabled="offset + PAGE_SIZE >= page.total"
          @click="offset += PAGE_SIZE"
        >
          {{ t('impersonations.next') }}
        </button>
      </nav>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { listImpersonations } from '@/api/impersonations'
import { queryKeys } from '@/queries/keys'
import type { ImpersonationFilters, ImpersonationSession } from '@/types'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridDateTime } from '@/utils/datetime'
import ImpersonationRequests from './ImpersonationRequests.vue'
import LoadingSpinner from './LoadingSpinner.vue'

const PAGE_SIZE = 50

const { t, locale } = useI18n()

// Los filtros se aplican al pulsar «Filtrar», no con cada tecla.
const draft = reactive({ q: '', date_from: '', date_to: '' })
const applied = ref({ q: '', date_from: '', date_to: '' })
const offset = ref(0)
const open = ref<string | null>(null)

const hasFilters = computed(() => Object.values(applied.value).some(Boolean))
const filters = computed<ImpersonationFilters>(() => {
  const { q, date_from, date_to } = applied.value
  return {
    limit: PAGE_SIZE,
    offset: offset.value,
    ...(q ? { q } : {}),
    ...(date_from ? { date_from } : {}),
    ...(date_to ? { date_to } : {}),
  }
})

function applyFilters(): void {
  applied.value = { q: draft.q.trim(), date_from: draft.date_from, date_to: draft.date_to }
  offset.value = 0
  open.value = null
}

function clearFilters(): void {
  Object.assign(draft, { q: '', date_from: '', date_to: '' })
  applyFilters()
}

// Cada inicio, fin o petición de una suplantación llega como evento y se vuelve a pedir.
const { data: page, isPending: loading, error: loadError } = useQuery({
  queryKey: computed(() => queryKeys.impersonationPage(filters.value)),
  queryFn: () => listImpersonations(filters.value),
  placeholderData: keepPreviousData,
})
const error = computed(() => (loadError.value ? apiErrorMessage(loadError.value, t('common.error_generic')) : null))

// «En curso» pasa a «Caducada» a la hora de caducar, sin que cambie nada en la
// base de datos (ni se vuelva a pedir): un solo temporizador a la próxima.
const now = ref(Date.now())
// setTimeout no admite esperas de más de ~24,8 días.
const MAX_DELAY = 2_147_483_647
let timer: ReturnType<typeof setTimeout> | undefined
watch(
  () => (page.value?.items ?? []).filter((s) => !s.ended_at).map((s) => Date.parse(s.expires_at)),
  function schedule(expiries) {
    clearTimeout(timer)
    now.value = Date.now()
    const next = Math.min(...expiries.filter((at) => at > now.value))
    if (Number.isFinite(next)) {
      timer = setTimeout(() => schedule(expiries), Math.min(next - now.value + 1000, MAX_DELAY))
    }
  },
  { immediate: true },
)
onBeforeUnmount(() => clearTimeout(timer))

function fmt(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { dateStyle: 'short', timeStyle: 'short' })
}

function time(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { timeStyle: 'short' })
}

function statusText(s: ImpersonationSession): string {
  if (s.ended_at) return t('impersonations.ended', { time: time(s.ended_at) })
  if (Date.parse(s.expires_at) > now.value) return t('impersonations.active', { time: time(s.expires_at) })
  return t('impersonations.expired', { time: time(s.expires_at) })
}
</script>
