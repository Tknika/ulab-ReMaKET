<template>
  <ModalShell :title="t('gateways.actions_title', { name: gateway.name })" max-width="52rem" @close="emit('close')">
    <div class="stack">
      <p class="text-sm">{{ t('gateways.actions_intro') }}</p>
      <div v-if="error" class="alert">{{ error }}</div>

      <div v-if="gateway.pending_action" class="hint-box flex items-center justify-between gap-3 flex-wrap">
        <span class="text-sm">
          {{
            t('gateways.action_pending', {
              action: t(`gateways.action.${gateway.pending_action}`),
              name: gateway.pending_action_by ?? '—',
              date: gateway.pending_action_at ? fmt(gateway.pending_action_at) : '—',
            })
          }}
        </span>
        <button type="button" class="button-secondary text-xs px-2 py-1" :disabled="busy" @click="cancel">
          {{ t('gateways.action_cancel') }}
        </button>
      </div>
      <p v-else-if="gateway.last_action && gateway.last_action_at" class="text-xs" style="color: var(--muted)">
        {{ t('gateways.action_last', { action: t(`gateways.action.${gateway.last_action}`), date: fmt(gateway.last_action_at) }) }}
      </p>

      <ul class="stack" style="gap: 0.75rem; list-style: none; padding: 0; margin: 0">
        <li v-for="action in available" :key="action" class="flex items-center justify-between gap-3 flex-wrap">
          <span class="text-sm" style="max-width: 32rem">
            <span class="font-medium">{{ t(`gateways.action.${action}`) }}</span>
            <span class="block text-xs" style="color: var(--muted)">{{ t(`gateways.action_hint.${action}`) }}</span>
          </span>
          <button
            type="button"
            :class="action === 'reboot' ? 'button-danger text-sm' : 'button-secondary text-sm'"
            :disabled="busy || gateway.pending_action === action"
            @click="request(action)"
          >
            {{ t(`gateways.action.${action}`) }}
          </button>
        </li>
      </ul>

      <section class="stack" style="gap: 0.5rem">
        <div class="flex items-center justify-between gap-3">
          <h3 class="font-medium">{{ t('gateways.log_title') }}</h3>
          <span v-if="log?.received_at" class="text-xs" style="color: var(--muted)">
            {{ t('gateways.log_received', { date: fmt(log.received_at) }) }}
          </span>
        </div>
        <p v-if="waitingLog" class="text-sm" style="color: var(--muted)">
          {{ t('gateways.log_waiting') }}
        </p>
        <p v-else-if="!log?.received_at" class="text-sm" style="color: var(--muted)">
          {{ t('gateways.log_none') }}
        </p>
        <p v-else-if="log?.received_at && log.lines.length === 0" class="text-sm" style="color: var(--muted)">
          {{ t('gateways.log_empty') }}
        </p>
        <pre
          v-if="log && log.lines.length > 0"
          class="hint-box font-mono"
          style="max-height: 24rem; overflow: auto; font-size: 0.75rem; white-space: pre-wrap; word-break: break-word"
        ><template v-for="(line, i) in log.lines" :key="i"><span :style="lineStyle(line.topics ?? [])">{{ line.time }}  {{ (line.topics ?? []).join(',') }}  {{ line.message }}</span>
</template></pre>
      </section>
    </div>
  </ModalShell>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { cancelGatewayAction, getGatewayLog, requestGatewayAction } from '@/api/gateways'
import { queryKeys } from '@/queries/keys'
import type { Gateway, GatewayAction } from '@/types'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridDateTime } from '@/utils/datetime'
import ModalShell from './ModalShell.vue'

const props = defineProps<{ gateway: Gateway }>()
const emit = defineEmits<{ close: [] }>()

const { t, locale } = useI18n()
const queryClient = useQueryClient()
// Cuando el gateway entrega la acción o envía el registro, llega un evento y
// se recargan el gateway y su registro.
const { data: log, error: logError } = useQuery({
  queryKey: computed(() => queryKeys.gatewayLog(props.gateway.id)),
  queryFn: () => getGatewayLog(props.gateway.id),
})
const actionError = ref<string | null>(null)
const error = computed(
  () => actionError.value ?? (logError.value ? apiErrorMessage(logError.value, t('common.error_generic')) : null),
)
const busy = ref(false)
// Desde que se pide el registro hasta que llega (también tras entregarse la acción).
const waitingLog = ref(false)

// Reintentar solo tiene sentido si la configuración ha fallado.
const available = computed<GatewayAction[]>(() =>
  props.gateway.config_state === 'FAILED' ? ['reboot', 'retry-config', 'send-log'] : ['reboot', 'send-log'],
)

function fmt(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { dateStyle: 'short', timeStyle: 'medium' })
}

function lineStyle(topics: string[]): Record<string, string> {
  if (topics.includes('error') || topics.includes('critical')) return { color: '#991b1b' }
  if (topics.includes('warning')) return { color: '#92400e' }
  return {}
}

async function run(fn: () => Promise<unknown>) {
  busy.value = true
  actionError.value = null
  try {
    await fn()
    await queryClient.invalidateQueries({ queryKey: queryKeys.gateways })
  } catch (e: unknown) {
    actionError.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    busy.value = false
  }
}

function request(action: GatewayAction) {
  if (action === 'reboot' && !confirm(t('gateways.reboot_confirm', { name: props.gateway.name }))) return
  return run(async () => {
    await requestGatewayAction(props.gateway.id, action)
    if (action === 'send-log') waitingLog.value = true
  })
}

function cancel() {
  return run(async () => {
    await cancelGatewayAction(props.gateway.id)
    waitingLog.value = false
  })
}

// Cuando llega un registro nuevo, se deja de esperar.
watch(
  () => props.gateway.log_received_at,
  () => {
    waitingLog.value = false
  },
)
</script>
