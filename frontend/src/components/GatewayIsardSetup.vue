<template>
  <ModalShell :title="t('gateways.isard_title', { name: gatewayName })" max-width="44rem" @close="emit('close')">
    <LoadingSpinner v-if="!setup && !error" :size="28" />
    <div v-if="error" class="alert">{{ error }}</div>

    <div v-if="setup" class="stack">
      <!-- Estado -->
      <ul class="stack text-sm" style="gap: 0.5rem">
        <li class="flex items-start gap-2">
          <span :class="['badge', setup.vpn_configured ? 'badge--ok' : 'badge--warn']">
            {{ setup.vpn_configured ? t('gateways.isard_vpn_ok') : t('gateways.isard_vpn_pending') }}
          </span>
          <span v-if="setup.vpn_configured" style="color: var(--muted)">
            {{ t('gateways.isard_vpn_details', { address: setup.vpn_address, endpoint: setup.vpn_endpoint, date: fmt(setup.vpn_configured_at) }) }}
          </span>
        </li>
        <li class="flex items-start gap-2">
          <span :class="['badge', setup.isard_synced ? 'badge--ok' : 'badge--neutral']">
            {{ setup.isard_synced ? t('gateways.isard_access_ok') : t('gateways.isard_access_pending') }}
          </span>
          <span style="color: var(--muted)">
            {{ setup.isard_synced ? t('gateways.isard_access_ok_help') : t('gateways.isard_access_pending_help') }}
          </span>
        </li>
      </ul>

      <!-- Pasos para el admin de IsardVDI -->
      <div v-if="!setup.vpn_configured || replacing" class="stack">
        <h3 class="font-bold" style="font-family: var(--font-display)">{{ t('gateways.isard_steps_title') }}</h3>
        <ol class="stack text-sm" style="gap: 1rem; padding-left: 1.25rem; list-style: decimal">
          <li class="stack" style="gap: 0.5rem">
            <span>{{ t('gateways.isard_step_create') }}</span>
            <CopyField :label="t('gateways.isard_field_name')" :value="setup.vpn_name" />
            <CopyField :label="t('gateways.isard_field_nets')" :value="setup.published_subnet" />
          </li>
          <li class="stack" style="gap: 0.5rem">
            <span>{{ t('gateways.isard_step_share') }}</span>
            <CopyField :label="t('gateways.isard_field_group')" :value="setup.isard_group_name" />
            <p v-if="!setup.isard_group_ready" class="hint-box">{{ t('gateways.isard_group_missing') }}</p>
          </li>
          <li class="stack" style="gap: 0.5rem">
            <span>{{ t('gateways.isard_step_upload') }}</span>
            <input type="file" accept=".conf,text/plain" class="text-sm" :aria-label="t('gateways.isard_conf_file')" @change="onFile" />
            <textarea
              v-model="conf"
              class="field font-mono text-xs"
              rows="7"
              :placeholder="t('gateways.isard_conf_placeholder')"
              :aria-label="t('gateways.isard_conf_text')"
            />
            <div class="flex gap-3 justify-end">
              <button v-if="replacing" type="button" class="button-secondary" @click="replacing = false">{{ t('common.cancel') }}</button>
              <button type="button" class="button-primary" :disabled="!conf.trim() || saving" @click="upload">
                {{ t('gateways.isard_conf_save') }}
              </button>
            </div>
          </li>
        </ol>
      </div>

      <div v-else class="flex gap-3 justify-end flex-wrap">
        <button type="button" class="button-secondary" @click="remove">{{ t('gateways.isard_conf_remove') }}</button>
        <button type="button" class="button-secondary" @click="replacing = true">{{ t('gateways.isard_conf_replace') }}</button>
      </div>
    </div>
  </ModalShell>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { getGatewayIsardSetup, removeGatewayVpnConf, uploadGatewayVpnConf } from '@/api/gateways'
import { queryKeys } from '@/queries/keys'
import type { GatewayIsardSetup } from '@/types'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridDateTime } from '@/utils/datetime'
import CopyField from './CopyField.vue'
import LoadingSpinner from './LoadingSpinner.vue'
import ModalShell from './ModalShell.vue'

const props = defineProps<{ gatewayId: string; gatewayName: string }>()
const emit = defineEmits<{ close: [] }>()

const { t, locale } = useI18n()
const queryClient = useQueryClient()

// Cuando isard-worker crea el grupo o añade el usuario de la maqueta, llega un
// evento del gateway y la ficha se actualiza sola.
const setupKey = computed(() => queryKeys.gatewayIsardSetup(props.gatewayId))
const { data: setup, error: loadError } = useQuery({
  queryKey: setupKey,
  queryFn: () => getGatewayIsardSetup(props.gatewayId),
})
const actionError = ref<string | null>(null)
const error = computed(
  () => actionError.value ?? (loadError.value ? apiErrorMessage(loadError.value, t('common.error_generic')) : null),
)
const conf = ref('')
const saving = ref(false)
const replacing = ref(false)

function fmt(iso: string | null): string {
  return iso ? formatMadridDateTime(iso, locale.value, { dateStyle: 'short', timeStyle: 'short' }) : ''
}

async function onFile(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (file) conf.value = await file.text()
}

async function run(action: () => Promise<GatewayIsardSetup>) {
  saving.value = true
  actionError.value = null
  try {
    queryClient.setQueryData(setupKey.value, await action())
    conf.value = ''
    replacing.value = false
    // La lista muestra si la VPN está configurada.
    await queryClient.invalidateQueries({ queryKey: queryKeys.gateways })
  } catch (e: unknown) {
    actionError.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    saving.value = false
  }
}

function upload() {
  void run(() => uploadGatewayVpnConf(props.gatewayId, conf.value))
}

function remove() {
  if (!confirm(t('gateways.isard_conf_remove_confirm'))) return
  void run(() => removeGatewayVpnConf(props.gatewayId))
}
</script>
