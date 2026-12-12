<template>
  <ModalShell :title="t('gateways.admin_title', { name: gateway.name })" max-width="36rem" @close="emit('close')">
    <div class="stack">
      <p class="text-sm">{{ t('gateways.admin_intro') }}</p>
      <div v-if="error" class="alert">{{ error }}</div>

      <template v-if="gateway.admin_password_custodied">
        <div class="stack" style="gap: 0.5rem">
          <CopyField :label="t('gateways.admin_user')" value="admin" />
          <CopyField v-if="credentials" :label="t('gateways.admin_password')" :value="credentials.password" />
          <div v-else class="flex items-center gap-2 flex-wrap">
            <span class="text-xs font-medium" style="color: var(--muted); min-width: 16rem">{{ t('gateways.admin_password') }}</span>
            <code class="hint-box font-mono" style="padding: 0.25rem 0.5rem">••••••••••••</code>
            <button type="button" class="button-secondary text-xs px-2 py-1" :disabled="busy" @click="reveal">
              {{ t('gateways.admin_reveal') }}
            </button>
          </div>
        </div>
        <CopyField
          v-if="credentials?.previous_password && !gateway.admin_password_applied"
          :label="t('gateways.admin_previous_password')"
          :value="credentials.previous_password"
        />
        <p v-if="credentials && !gateway.admin_password_applied" class="hint-box">{{ t('gateways.admin_not_applied') }}</p>
        <p class="text-xs" style="color: var(--muted)">
          {{ t('gateways.admin_logged') }}
          <template v-if="gateway.admin_password_revealed_at">
            {{ t('gateways.admin_last_revealed', { date: fmt(gateway.admin_password_revealed_at), name: gateway.admin_password_revealed_by ?? '—' }) }}
          </template>
        </p>
        <div class="flex justify-end">
          <button type="button" class="button-secondary text-sm" :disabled="busy" @click="rotate">{{ t('gateways.admin_rotate') }}</button>
        </div>
      </template>
      <p v-else class="hint-box">{{ t('gateways.admin_none') }}</p>
    </div>
  </ModalShell>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQueryClient } from '@tanstack/vue-query'
import { revealGatewayAdminPassword, rotateGatewayAdminPassword } from '@/api/gateways'
import { queryKeys } from '@/queries/keys'
import type { Gateway, GatewayAdminPassword } from '@/types'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridDateTime } from '@/utils/datetime'
import CopyField from './CopyField.vue'
import ModalShell from './ModalShell.vue'

// `gateway` sale de la lista, que se recarga con cada aviso del servidor: así se
// ve cuándo el gateway aplica la contraseña nueva y quién la consultó por última vez.
const props = defineProps<{ gateway: Gateway }>()
const emit = defineEmits<{ close: [] }>()

const { t, locale } = useI18n()
const queryClient = useQueryClient()
const credentials = ref<GatewayAdminPassword | null>(null)
const error = ref<string | null>(null)
const busy = ref(false)

// Si otra persona la cambia, la que se muestra ya no vale.
watch(
  () => props.gateway.admin_password_set_at,
  () => {
    credentials.value = null
  },
)

function fmt(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { dateStyle: 'short', timeStyle: 'short' })
}

async function run(action: () => Promise<void>) {
  busy.value = true
  error.value = null
  try {
    await action()
    await queryClient.invalidateQueries({ queryKey: queryKeys.gateways })
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    busy.value = false
  }
}

function reveal() {
  return run(async () => {
    credentials.value = await revealGatewayAdminPassword(props.gateway.id)
  })
}

function rotate() {
  if (!confirm(t('gateways.admin_rotate_confirm'))) return
  return run(async () => {
    await rotateGatewayAdminPassword(props.gateway.id)
    credentials.value = null
  })
}
</script>
