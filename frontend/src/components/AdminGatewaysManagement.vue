<template>
  <div class="stack">
    <div class="flex items-center justify-between gap-4 flex-wrap">
      <p class="text-sm" style="color: var(--muted); max-width: 48rem">{{ t('gateways.intro') }}</p>
      <button class="button-primary text-sm" @click="openCreate">+ {{ t('gateways.add') }}</button>
    </div>

    <div v-if="error" class="alert">{{ error }}</div>
    <div v-if="success" class="alert-success">{{ success }}</div>

    <LoadingSpinner v-if="loading && gateways.length === 0" :size="32" />

    <div v-else class="panel" style="padding: 0; overflow-x: auto">
      <table class="data-table">
        <thead>
          <tr>
            <th>{{ t('gateways.name') }}</th>
            <th>{{ t('gateways.center') }}</th>
            <th>{{ t('gateways.status') }}</th>
            <th>{{ t('gateways.device') }}</th>
            <th>{{ t('gateways.wan') }}</th>
            <th>{{ t('common.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="gw in gateways" :key="gw.id">
            <td class="font-medium">{{ gw.name }}</td>
            <td>
              <template v-if="gw.training_center_name">
                {{ gw.training_center_name }}
                <div class="text-xs" style="color: var(--muted)">
                  {{ gw.mockup_name ? t('gateways.in_mockup', { name: gw.mockup_name }) : t('gateways.no_mockup') }}
                </div>
              </template>
              <span v-else style="color: var(--muted)">{{ t('gateways.no_center') }}</span>
            </td>
            <td>
              <GatewayStatusBadge :status="gw" />
              <span :class="['badge mt-1', gw.vpn_configured ? 'badge--ok' : 'badge--warn']">
                {{ gw.vpn_configured ? t('gateways.isard_vpn_ok') : t('gateways.isard_vpn_pending') }}
              </span>
              <span
                v-if="gw.connection !== 'PENDING'"
                :class="['badge mt-1', CONFIG_BADGE[gw.config_state]]"
                :title="gw.config_error ?? undefined"
              >
                {{ t(`gateways.config_state.${gw.config_state}`) }}
              </span>
              <div v-if="gw.config_state === 'FAILED' && gw.config_error" class="text-xs mt-1" style="color: #991b1b">
                {{ t('gateways.config_failed', { error: gw.config_error.replace(/^[0-9a-f]+: /, '') }) }}
              </div>
              <div v-if="gw.enrollment_expires_at" class="text-xs mt-1" style="color: var(--muted)">
                {{ t('gateways.code_pending_until', { date: fmt(gw.enrollment_expires_at) }) }}
              </div>
              <div v-else-if="gw.last_seen_at" class="text-xs mt-1" style="color: var(--muted)">
                {{ t('gateways.last_seen_at', { date: fmt(gw.last_seen_at) }) }}
              </div>
            </td>
            <td class="text-sm">
              <template v-if="gw.model">
                {{ gw.model }} · RouterOS {{ gw.routeros_version }}
                <div class="text-xs" style="color: var(--muted)">
                  {{ t('gateways.serial') }} {{ gw.serial }}
                  <template v-if="gw.uptime_seconds !== null">
                    · {{ uptimeText(gw.uptime_seconds) }}
                  </template>
                </div>
                <span v-if="gw.agent_outdated" class="badge badge--warn mt-1">{{ t('gateways.agent_outdated') }}</span>
              </template>
              <span v-else style="color: var(--muted)">—</span>
            </td>
            <td class="text-sm">{{ gw.wan_address ?? '—' }}</td>
            <td>
              <div class="flex gap-2">
                <button class="btn-icon" :title="t('gateways.edit')" :aria-label="t('gateways.edit')" @click="openEdit(gw)">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z" />
                  </svg>
                </button>
                <button class="btn-icon" :title="t('gateways.admin_access')" :aria-label="t('gateways.admin_access')" @click="adminFor = gw.id">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                  </svg>
                </button>
                <button class="btn-icon" :title="t('gateways.isard')" :aria-label="t('gateways.isard')" @click="isardFor = gw">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 15a4 4 0 004 4h9a5 5 0 10-.1-9.999 5.002 5.002 0 10-9.78 2.096A4.001 4.001 0 003 15z" />
                  </svg>
                </button>
                <button class="btn-icon" :title="t('gateways.new_code')" :aria-label="t('gateways.new_code')" @click="handleRenew(gw)">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 7a2 2 0 012 2m4 0a6 6 0 01-7.743 5.743L11 17H9v2H7v2H4a1 1 0 01-1-1v-2.586a1 1 0 01.293-.707l5.964-5.964A6 6 0 1121 9z" />
                  </svg>
                </button>
                <button class="btn-icon--danger" :title="t('common.delete')" :aria-label="t('common.delete')" @click="destroy(gw.id)">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                  </svg>
                </button>
              </div>
            </td>
          </tr>
          <tr v-if="gateways.length === 0">
            <td colspan="6" class="text-center py-8" style="color: var(--muted)">{{ t('gateways.empty') }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Alta / edición -->
    <ModalShell v-if="formOpen" :title="editing ? t('gateways.edit') : t('gateways.add')" max-width="32rem" @close="closeForm">
      <form class="stack" @submit.prevent="handleSave">
        <div class="field-row">
          <label for="gw-name" class="text-sm font-medium" style="color: var(--muted)">{{ t('gateways.name') }}</label>
          <input
            id="gw-name"
            v-model="form.name"
            type="text"
            class="field"
            maxlength="64"
            pattern="[A-Za-z0-9][A-Za-z0-9._\-]*"
            :title="t('gateways.name_hint')"
            required
          />
          <p class="text-xs" style="color: var(--muted)">{{ t('gateways.name_hint') }}</p>
        </div>
        <div class="field-row">
          <label for="gw-center" class="text-sm font-medium" style="color: var(--muted)">{{ t('gateways.center') }}</label>
          <select id="gw-center" v-model="form.training_center_id" class="field">
            <option :value="null">{{ t('gateways.no_center') }}</option>
            <option v-for="c in centers" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
          <p class="text-xs" style="color: var(--muted)">{{ t('gateways.center_hint') }}</p>
        </div>
        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary" @click="closeForm">{{ t('common.cancel') }}</button>
          <button type="submit" class="button-primary" :disabled="saving">{{ t('common.save') }}</button>
        </div>
      </form>
    </ModalShell>

    <!-- Conexión con IsardVDI (Remote VPN) -->
    <GatewayIsardSetup
      v-if="isardFor"
      :gateway-id="isardFor.id"
      :gateway-name="isardFor.name"
      @close="isardFor = null"
      @changed="load"
    />

    <!-- Acceso de administración (contraseña custodiada) -->
    <GatewayAdminAccess v-if="adminGateway" :gateway="adminGateway" @close="adminFor = null" @changed="load" />

    <!-- Código de alta: solo se muestra una vez -->
    <ModalShell v-if="enrollment" :title="t('gateways.enroll_title', { name: enrollment.gateway.name })" max-width="44rem" @close="enrollment = null">
      <div class="stack">
        <p class="text-sm">{{ t('gateways.enroll_help') }}</p>
        <pre class="hint-box" style="white-space: pre-wrap; word-break: break-all; font-size: 0.8rem">{{ enrollment.command }}</pre>
        <div class="flex items-center justify-between gap-3 flex-wrap">
          <p class="text-xs" style="color: var(--muted)">
            {{ t('gateways.enroll_expires', { date: fmt(enrollment.expires_at) }) }}
          </p>
          <button type="button" class="button-primary text-sm" @click="copyCommand">
            {{ copied ? t('gateways.copied') : t('gateways.copy') }}
          </button>
        </div>
        <p class="hint-box">{{ t('gateways.enroll_once') }}</p>
      </div>
    </ModalShell>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  createGateway,
  deleteGateway,
  listGateways,
  renewGatewayEnrollment,
  updateGateway,
} from '@/api/gateways'
import { listCenters } from '@/api/trainingCenters'
import type { Gateway, GatewayConfigState, GatewayEnrollment, GatewayInput, ManagedTrainingCenter } from '@/types'
import { useCrud } from '@/composables/useCrud'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridDateTime } from '@/utils/datetime'
import GatewayAdminAccess from './GatewayAdminAccess.vue'
import GatewayIsardSetup from './GatewayIsardSetup.vue'
import GatewayStatusBadge from './GatewayStatusBadge.vue'
import LoadingSpinner from './LoadingSpinner.vue'
import ModalShell from './ModalShell.vue'

const { t, locale } = useI18n()

const enrollment = ref<GatewayEnrollment | null>(null)
const isardFor = ref<Gateway | null>(null)
// Por id: así la ficha muestra los datos recargados (p. ej. la última consulta).
const adminFor = ref<string | null>(null)
const adminGateway = computed(() => gateways.value.find((g) => g.id === adminFor.value) ?? null)

// Estado de la configuración del gateway respecto a la que pide ReMaKET.
const CONFIG_BADGE: Record<GatewayConfigState, string> = {
  APPLIED: 'badge--ok',
  PENDING: 'badge--neutral',
  FAILED: 'badge--danger',
  UNAVAILABLE: 'badge--warn',
}
const copied = ref(false)

const {
  items: gateways,
  loading,
  saving,
  error,
  success,
  load,
  save,
  destroy,
} = useCrud<Gateway, GatewayInput>({
  list: listGateways,
  // Al crear, la respuesta trae el código de alta, que se muestra una sola vez.
  create: async (dto) => {
    enrollment.value = await createGateway(dto)
  },
  update: updateGateway,
  remove: deleteGateway,
  messages: {
    created: t('gateways.created'),
    updated: t('gateways.updated'),
    deleted: t('gateways.deleted'),
  },
  fallbackError: t('common.error_generic'),
  confirmDelete: () => confirm(t('gateways.confirm_delete')),
})

const centers = ref<ManagedTrainingCenter[]>([])
const formOpen = ref(false)
const editing = ref<Gateway | null>(null)
const form = ref<GatewayInput>({ name: '', training_center_id: null })

function fmt(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { dateStyle: 'short', timeStyle: 'short' })
}

function uptimeText(seconds: number): string {
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  return days > 0
    ? t('gateways.uptime', { days, hours })
    : t('gateways.uptime_short', { hours, minutes })
}

async function loadCenters() {
  try {
    centers.value = await listCenters()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  }
}

function openCreate() {
  editing.value = null
  form.value = { name: '', training_center_id: null }
  formOpen.value = true
  void loadCenters()
}

function openEdit(gw: Gateway) {
  editing.value = gw
  form.value = { name: gw.name, training_center_id: gw.training_center_id }
  formOpen.value = true
  void loadCenters()
}

async function handleSave() {
  // Cambiar de centro deja el gateway sin maqueta: se pide confirmación.
  const gw = editing.value
  if (gw?.mockup_id && gw.training_center_id !== form.value.training_center_id) {
    if (!confirm(t('gateways.center_change_confirm', { mockup: gw.mockup_name ?? '' }))) return
  }
  const ok = await save(gw?.id ?? null, { ...form.value })
  if (ok) closeForm()
}

function closeForm() {
  formOpen.value = false
  editing.value = null
}


async function handleRenew(gw: Gateway) {
  if (!confirm(t('gateways.new_code_confirm', { name: gw.name }))) return
  error.value = null
  try {
    enrollment.value = await renewGatewayEnrollment(gw.id)
    await load()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  }
}

async function copyCommand() {
  if (!enrollment.value) return
  try {
    await navigator.clipboard.writeText(enrollment.value.command)
    copied.value = true
    setTimeout(() => (copied.value = false), 2000)
  } catch {
    // Sin permiso de portapapeles: el texto sigue visible para copiarlo a mano.
  }
}

// Refresco silencioso para ver llegar los heartbeats sin recargar la página.
let timer: ReturnType<typeof setInterval> | undefined
let unmounted = false
onMounted(async () => {
  await load()
  // Se puede salir de la página durante la primera carga.
  if (unmounted) return
  timer = setInterval(async () => {
    try {
      gateways.value = await listGateways()
    } catch {
      // El siguiente intento lo volverá a probar.
    }
  }, 30_000)
})
onUnmounted(() => {
  unmounted = true
  clearInterval(timer)
})
</script>
