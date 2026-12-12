<template>
  <div class="stack">
    <p class="text-sm" style="color: var(--muted); max-width: 48rem">{{ t('gateways.center_intro') }}</p>

    <div v-if="error || loadError" class="alert">{{ error ?? loadError }}</div>
    <div v-if="success" class="alert-success">{{ success }}</div>

    <LoadingSpinner v-if="loading && gateways.length === 0" :size="32" />

    <div v-else class="panel" style="padding: 0; overflow-x: auto">
      <table class="data-table">
        <thead>
          <tr>
            <th>{{ t('gateways.status') }}</th>
            <th>{{ t('gateways.name') }}</th>
            <th>{{ t('gateways.mockup') }}</th>
            <th>{{ t('common.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="gw in gateways" :key="gw.id">
            <td>
              <GatewayStatusBadge :status="gw" />
              <!-- Solo sin conexión: mientras llegan avisos, el estado ya lo dice. -->
              <div v-if="gw.connection === 'OFFLINE' && gw.last_seen_at" class="text-xs mt-1" style="color: var(--muted)">
                {{ t('gateways.last_seen_at', { date: fmt(gw.last_seen_at) }) }}
              </div>
            </td>
            <td class="font-medium">{{ gw.name }}</td>
            <td>
              <span v-if="gw.mockup_id" class="inline-flex items-center gap-1.5">
                <svg class="h-4 w-4 shrink-0" viewBox="0 0 20 20" fill="#16a34a" aria-hidden="true">
                  <path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.857-9.809a.75.75 0 00-1.214-.882l-3.483 4.79-1.88-1.88a.75.75 0 10-1.06 1.061l2.5 2.5a.75.75 0 001.137-.089l4-5.5z" clip-rule="evenodd" />
                </svg>
                <span class="sr-only">{{ t('gateways.assigned') }}:</span>
                {{ gw.mockup_name }}
                <span v-if="gw.devices_total" class="text-xs" style="color: var(--muted)">
                  · {{ t('gateways.devices_summary', { up: gw.devices_up, total: gw.devices_total }) }}
                </span>
              </span>
              <span v-else class="inline-flex items-center gap-1.5" style="color: var(--muted)">
                <svg class="h-4 w-4 shrink-0" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-dasharray="3 2" aria-hidden="true">
                  <circle cx="10" cy="10" r="7.25" />
                </svg>
                {{ t('gateways.no_mockup') }}
              </span>
            </td>
            <td>
              <button class="button-secondary text-xs px-3 py-1.5" @click="openConfig(gw)">
                {{ t('gateways.configure') }}
              </button>
            </td>
          </tr>
          <tr v-if="gateways.length === 0">
            <td colspan="4" class="text-center py-8" style="color: var(--muted)">{{ t('gateways.center_empty') }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <ModalShell v-if="editing" :title="t('gateways.configure_title', { name: editing.name })" max-width="32rem" @close="editing = null">
      <form class="stack" @submit.prevent="handleSave">
        <div class="flex items-center gap-3 flex-wrap">
          <GatewayStatusBadge :status="editing" />
        </div>
        <div class="field-row">
          <label for="gw-mockup" class="text-sm font-medium" style="color: var(--muted)">{{ t('gateways.mockup') }}</label>
          <select id="gw-mockup" v-model="selectedMockup" class="field">
            <option :value="null">{{ t('gateways.no_mockup') }}</option>
            <option v-for="m in assignableMockups" :key="m.id" :value="m.id">{{ mockupName(m) }}</option>
          </select>
          <p class="text-xs" style="color: var(--muted)">{{ t('gateways.assign_hint') }}</p>
        </div>
        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary" @click="editing = null">{{ t('common.cancel') }}</button>
          <button type="submit" class="button-primary" :disabled="saving">{{ t('common.save') }}</button>
        </div>
      </form>
    </ModalShell>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { assignCenterGateway, listCenterGateways } from '@/api/gateways'
import { listManagedMockups } from '@/api/mockups'
import type { CenterGateway, ManagedMockupSummary } from '@/types'
import { useLocale } from '@/composables/useLocale'
import { queryKeys } from '@/queries/keys'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridDateTime } from '@/utils/datetime'
import { pickTranslation } from '@/utils/i18n'
import GatewayStatusBadge from './GatewayStatusBadge.vue'
import LoadingSpinner from './LoadingSpinner.vue'
import ModalShell from './ModalShell.vue'

const { t, locale } = useI18n()
const { currentLocale } = useLocale()

const queryClient = useQueryClient()
const { data, isPending: loading, error: queryError } = useQuery({
  queryKey: queryKeys.centerGateways,
  queryFn: listCenterGateways,
})
const gateways = computed<CenterGateway[]>(() => data.value ?? [])
const loadError = computed(() => (queryError.value ? apiErrorMessage(queryError.value, t('common.error_generic')) : null))
const mockups = ref<ManagedMockupSummary[]>([])
const saving = ref(false)
const error = ref<string | null>(null)
const success = ref<string | null>(null)
const editing = ref<CenterGateway | null>(null)
const selectedMockup = ref<string | null>(null)

// Una maqueta solo puede tener un gateway: se ofrecen las libres y la actual.
const assignableMockups = computed(() =>
  mockups.value.filter((m) => !m.gateway || m.gateway.id === editing.value?.id),
)

function mockupName(m: ManagedMockupSummary): string {
  return pickTranslation(m.translations, currentLocale.value)?.name ?? '—'
}

function fmt(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { dateStyle: 'short', timeStyle: 'short' })
}

async function openConfig(gw: CenterGateway) {
  error.value = null
  success.value = null
  editing.value = gw
  selectedMockup.value = gw.mockup_id
  try {
    mockups.value = await listManagedMockups()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  }
}

async function handleSave() {
  if (!editing.value) return
  saving.value = true
  error.value = null
  try {
    await assignCenterGateway(editing.value.id, selectedMockup.value)
    success.value = t('gateways.assignment_saved')
    editing.value = null
    // Mis maquetas muestra el gateway de cada una.
    await Promise.all(
      [queryKeys.gateways, queryKeys.managedMockups].map((queryKey) => queryClient.invalidateQueries({ queryKey })),
    )
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
    editing.value = null
  } finally {
    saving.value = false
  }
}
</script>
