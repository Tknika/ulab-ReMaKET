<template>
  <ModalShell :title="t('gateways.backups_title', { name: gateway.name })" max-width="56rem" @close="emit('close')">
    <div class="stack">
      <p class="text-sm">{{ t('gateways.backups_intro') }}</p>
      <div v-if="error" class="alert">{{ error }}</div>

      <div class="flex items-center justify-between gap-3 flex-wrap">
        <span class="text-xs" style="color: var(--muted)">
          <template v-if="gateway.pending_action === 'backup' || waiting">{{ t('gateways.backup_pending') }}</template>
          <template v-else-if="gateway.backup_checked_at">
            {{ t('gateways.backup_checked', { date: fmt(gateway.backup_checked_at) }) }}
          </template>
          <template v-else>{{ t('gateways.backup_never') }}</template>
        </span>
        <button
          type="button"
          class="button-secondary text-sm"
          :disabled="busy || gateway.pending_action === 'backup'"
          @click="backupNow"
        >
          {{ t('gateways.backup_now') }}
        </button>
      </div>

      <LoadingSpinner v-if="loading && backups.length === 0" :size="24" />
      <p v-else-if="backups.length === 0" class="text-sm" style="color: var(--muted)">{{ t('gateways.backups_empty') }}</p>

      <ul v-else class="stack" style="gap: 0.5rem; list-style: none; padding: 0; margin: 0">
        <li v-for="backup in backups" :key="backup.id" class="panel" style="padding: 0.75rem">
          <div class="flex items-center justify-between gap-3 flex-wrap">
            <div class="text-sm">
              <span class="font-medium">{{ fmt(backup.created_at) }}</span>
              <span style="color: var(--muted)"> · RouterOS {{ backup.routeros_version ?? '—' }}</span>
              <span v-if="backup.manual_change" class="badge badge--warn ml-2">{{ t('gateways.manual_change') }}</span>
              <div v-if="backup.changed_sections?.length" class="text-xs mt-1" style="color: var(--muted)">
                {{ t('gateways.backup_sections', { sections: backup.changed_sections.join(', ') }) }}
              </div>
              <div v-if="backup.manual_change && backup.reviewed_at" class="text-xs mt-1" style="color: var(--muted)">
                {{ t('gateways.backup_reviewed', { name: backup.reviewed_by ?? '—', date: fmt(backup.reviewed_at) }) }}
              </div>
            </div>
            <div class="flex gap-2 flex-wrap">
              <button
                v-if="backup.manual_change && !backup.reviewed_at"
                type="button"
                class="button-secondary text-xs px-2 py-1"
                :disabled="busy"
                @click="review(backup)"
              >
                {{ t('gateways.backup_review') }}
              </button>
              <button
                v-if="backup.changed_sections?.length"
                type="button"
                class="button-secondary text-xs px-2 py-1"
                :aria-expanded="openDiff === backup.id"
                @click="toggleDiff(backup)"
              >
                {{ openDiff === backup.id ? t('gateways.backup_hide_changes') : t('gateways.backup_changes') }}
              </button>
              <button type="button" class="button-secondary text-xs px-2 py-1" :disabled="busy" @click="download(backup)">
                {{ t('gateways.backup_download') }}
              </button>
            </div>
          </div>
          <pre
            v-if="openDiff === backup.id"
            class="hint-box font-mono mt-2"
            style="max-height: 24rem; overflow: auto; font-size: 0.75rem; white-space: pre-wrap; word-break: break-word"
          ><span v-for="(line, i) in diffLines" :key="i" :style="diffStyle(line)">{{ line }}
</span></pre>
        </li>
      </ul>
    </div>
  </ModalShell>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  getGatewayBackup,
  getGatewayBackupDiff,
  listGatewayBackups,
  requestGatewayAction,
  reviewGatewayBackup,
} from '@/api/gateways'
import type { Gateway, GatewayBackup } from '@/types'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridDateTime } from '@/utils/datetime'
import LoadingSpinner from './LoadingSpinner.vue'
import ModalShell from './ModalShell.vue'

const props = defineProps<{ gateway: Gateway }>()
const emit = defineEmits<{ close: []; changed: [] }>()

const { t, locale } = useI18n()
const backups = ref<GatewayBackup[]>([])
const loading = ref(false)
const busy = ref(false)
const error = ref<string | null>(null)
const openDiff = ref<string | null>(null)
const diffLines = ref<string[]>([])
// Desde que se pide una copia hasta que llega (también tras entregarse la acción).
const waiting = ref(false)

function fmt(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { dateStyle: 'short', timeStyle: 'short' })
}

function diffStyle(line: string): Record<string, string> {
  if (line.startsWith('+++') || line.startsWith('---')) return { color: 'var(--muted)' }
  if (line.startsWith('+')) return { color: '#166534' }
  if (line.startsWith('-')) return { color: '#991b1b' }
  if (line.startsWith('@@')) return { color: 'var(--muted)' }
  return {}
}

async function load() {
  loading.value = true
  try {
    backups.value = await listGatewayBackups(props.gateway.id)
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    loading.value = false
  }
}

async function run(fn: () => Promise<unknown>) {
  busy.value = true
  error.value = null
  try {
    await fn()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    busy.value = false
  }
}

function backupNow() {
  return run(async () => {
    await requestGatewayAction(props.gateway.id, 'backup')
    waiting.value = true
    emit('changed')
  })
}

function review(backup: GatewayBackup) {
  return run(async () => {
    const updated = await reviewGatewayBackup(props.gateway.id, backup.id)
    backups.value = backups.value.map((b) => (b.id === updated.id ? updated : b))
    emit('changed')
  })
}

async function toggleDiff(backup: GatewayBackup) {
  if (openDiff.value === backup.id) {
    openDiff.value = null
    return
  }
  await run(async () => {
    diffLines.value = (await getGatewayBackupDiff(props.gateway.id, backup.id)).split('\n')
    openDiff.value = backup.id
  })
}

function download(backup: GatewayBackup) {
  return run(async () => {
    const text = await getGatewayBackup(props.gateway.id, backup.id)
    const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
    const link = document.createElement('a')
    link.href = url
    link.download = `${props.gateway.name}-${backup.created_at.slice(0, 16).replace(/[-:T]/g, '')}.rsc`
    link.click()
    URL.revokeObjectURL(url)
  })
}

// Cuando el gateway envía una copia, se recarga la lista.
watch(
  () => props.gateway.backup_checked_at,
  () => {
    waiting.value = false
    load()
  },
)

// Mientras se espera la copia pedida, se refresca a menudo.
let timer: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  load()
  timer = setInterval(() => {
    if (props.gateway.pending_action === 'backup' || waiting.value) emit('changed')
  }, 5_000)
})
onUnmounted(() => clearInterval(timer))
</script>
