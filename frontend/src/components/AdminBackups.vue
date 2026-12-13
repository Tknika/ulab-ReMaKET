<template>
  <div class="stack">
    <p class="text-sm" style="color: var(--muted)">{{ t('backups.intro') }}</p>
    <div v-if="error" class="alert">{{ error }}</div>

    <LoadingSpinner v-if="loading" :size="32" />

    <template v-else-if="status">
      <section class="panel stack" data-test="summary">
        <div class="flex items-center gap-3 flex-wrap">
          <span class="badge" :class="stateBadge">{{ t(`backups.state_${state}`) }}</span>
          <span class="text-sm">
            <template v-if="last">{{ t('backups.last_success', { date: fmt(last.finished_at) }) }}</template>
            <template v-else>{{ t('backups.never') }}</template>
          </span>
        </div>
        <p class="text-sm">{{ t(`backups.state_${state}_help`, { hours: status.max_age_hours }) }}</p>

        <dl v-if="last" class="grid gap-x-6 gap-y-2 text-sm" style="grid-template-columns: max-content 1fr">
          <dt style="color: var(--muted)">{{ t('backups.host') }}</dt>
          <dd>{{ last.host ?? '—' }}</dd>
          <dt style="color: var(--muted)">{{ t('backups.repository') }}</dt>
          <dd class="font-mono break-all">{{ last.repository ?? '—' }}</dd>
          <dt style="color: var(--muted)">{{ t('backups.retention') }}</dt>
          <dd>{{ retention(last) }}</dd>
          <dt style="color: var(--muted)">{{ t('backups.snapshots') }}</dt>
          <dd>{{ last.snapshot_count ?? '—' }}</dd>
          <dt style="color: var(--muted)">{{ t('backups.version') }}</dt>
          <dd class="font-mono">{{ last.version ?? '—' }}</dd>
        </dl>
      </section>

      <p v-if="status.runs.length === 0" class="text-sm" style="color: var(--muted)">{{ t('backups.empty') }}</p>

      <div v-else class="panel" style="padding: 0; overflow-x: auto">
        <table class="data-table">
          <thead>
            <tr>
              <th>{{ t('backups.started') }}</th>
              <th>{{ t('common.status') }}</th>
              <th>{{ t('backups.duration') }}</th>
              <th>{{ t('backups.size') }}</th>
              <th>{{ t('backups.added') }}</th>
              <th>{{ t('backups.snapshot') }}</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="run in status.runs" :key="run.id">
              <tr>
                <td class="whitespace-nowrap">{{ fmt(run.started_at) }}</td>
                <td>
                  <span class="badge" :class="run.succeeded ? 'badge--ok' : 'badge--danger'">
                    {{ run.succeeded ? t('backups.ok') : t('backups.failed') }}
                  </span>
                  <button
                    v-if="run.error"
                    type="button"
                    class="link-button text-xs ml-2"
                    :aria-expanded="openError === run.id"
                    @click="openError = openError === run.id ? null : run.id"
                  >
                    {{ openError === run.id ? t('backups.hide_error') : t('backups.show_error') }}
                  </button>
                </td>
                <td class="whitespace-nowrap">{{ duration(run) }}</td>
                <td class="whitespace-nowrap">{{ bytes(run.total_bytes) }}</td>
                <td class="whitespace-nowrap">{{ bytes(run.added_bytes) }}</td>
                <td class="font-mono">{{ run.snapshot_id?.slice(0, 8) ?? '—' }}</td>
              </tr>
              <tr v-if="openError === run.id">
                <td colspan="6">
                  <pre
                    class="hint-box font-mono"
                    style="max-height: 20rem; overflow: auto; white-space: pre-wrap; word-break: break-word"
                  >{{ run.error }}</pre>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>

      <p class="text-xs" style="color: var(--muted)">{{ t('backups.restore_hint') }}</p>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery } from '@tanstack/vue-query'
import { getBackupStatus } from '@/api/backups'
import { queryKeys } from '@/queries/keys'
import type { BackupRun } from '@/types'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridDateTime } from '@/utils/datetime'
import LoadingSpinner from './LoadingSpinner.vue'

const { t, locale } = useI18n()

// Cada copia que registra el servidor llega como evento y se vuelve a pedir.
const { data: status, isPending: loading, error: loadError } = useQuery({
  queryKey: queryKeys.backups,
  queryFn: getBackupStatus,
})
const error = computed(() => (loadError.value ? apiErrorMessage(loadError.value, t('common.error_generic')) : null))
const last = computed(() => status.value?.last_success ?? null)
const openError = ref<string | null>(null)

// La última copia correcta deja de estar al día a una hora fija: un solo
// temporizador a esa hora, sin refrescos periódicos.
const now = ref(Date.now())
const staleAt = computed(() =>
  last.value && status.value ? Date.parse(last.value.finished_at) + status.value.max_age_hours * 3_600_000 : null,
)
// setTimeout no admite esperas de más de ~24,8 días.
const MAX_DELAY = 2_147_483_647
let timer: ReturnType<typeof setTimeout> | undefined
watch(
  staleAt,
  (at) => {
    clearTimeout(timer)
    now.value = Date.now()
    if (at !== null && at > now.value) {
      timer = setTimeout(() => (now.value = Date.now()), Math.min(at - now.value + 1000, MAX_DELAY))
    }
  },
  { immediate: true },
)
onBeforeUnmount(() => clearTimeout(timer))

type State = 'none' | 'stale' | 'failing' | 'ok'
const state = computed<State>(() => {
  if (!last.value || staleAt.value === null) return 'none'
  if (now.value >= staleAt.value) return 'stale'
  if (status.value?.runs[0] && !status.value.runs[0].succeeded) return 'failing'
  return 'ok'
})
const stateBadge = computed(() => ({ none: 'badge--danger', stale: 'badge--danger', failing: 'badge--warn', ok: 'badge--ok' })[state.value])

function fmt(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { dateStyle: 'short', timeStyle: 'short' })
}

function duration(run: BackupRun): string {
  const seconds = Math.max(0, Math.round((Date.parse(run.finished_at) - Date.parse(run.started_at)) / 1000))
  return seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`
}

function bytes(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let n = value
  let i = 0
  while (n >= 1000 && i < units.length - 1) {
    n /= 1000
    i++
  }
  return `${new Intl.NumberFormat(locale.value, { maximumFractionDigits: i === 0 ? 0 : 1 }).format(n)} ${units[i]}`
}

function retention(run: BackupRun): string {
  if (run.keep_daily === null && run.keep_weekly === null && run.keep_monthly === null) return '—'
  return t('backups.retention_value', {
    daily: run.keep_daily ?? 0,
    weekly: run.keep_weekly ?? 0,
    monthly: run.keep_monthly ?? 0,
  })
}
</script>
