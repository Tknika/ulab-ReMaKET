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
              <div class="text-xs mt-1" style="color: var(--muted)">
                <template v-if="['CONFIG_FAILED', 'CONFIG_UNAVAILABLE'].includes(health(gw)) && gw.config_error">
                  <span style="color: #991b1b">{{ configError(gw) }}</span>
                </template>
                <!-- Túnel caído: la causa probable (la calcula la API) y el diagnóstico completo. -->
                <template v-else-if="health(gw) === 'TUNNEL_DOWN' && gw.tunnel_diagnosis">
                  <span style="color: #991b1b" data-tunnel-cause>{{ tunnelCause(gw.tunnel_diagnosis) }}</span>
                  ·
                  <button type="button" class="link-button" @click="tunnelFor = gw.id">{{ t('gateways.tunnel.show') }}</button>
                </template>
                <template v-else-if="gw.connection === 'PENDING'">
                  {{ gw.enrollment_expires_at ? t('gateways.code_pending_until', { date: fmt(gw.enrollment_expires_at) }) : t('gateways.code_expired') }}
                </template>
                <template v-else>
                  <button v-if="health(gw) === 'NO_VPN'" type="button" class="link-button" @click="isardFor = gw">
                    {{ t('gateways.connect_isard') }}
                  </button>
                  <!-- Solo sin conexión: mientras llegan avisos, el estado ya lo dice. -->
                  <template v-else-if="gw.connection === 'OFFLINE' && gw.last_seen_at">{{ t('gateways.last_seen_at', { date: fmt(gw.last_seen_at) }) }}</template>
                </template>
              </div>
              <!-- Lo que pide revisión, aparte del estado. -->
              <button
                v-if="gw.manual_change_at"
                type="button"
                class="warning-link"
                :title="t('gateways.manual_change_since', { date: fmt(gw.manual_change_at) })"
                @click="backupsFor = gw.id"
              >
                {{ t('gateways.manual_change_pending') }}
              </button>
              <button v-if="gw.agent_outdated" type="button" class="warning-link" @click="handleRenew(gw)">
                {{ t('gateways.agent_outdated') }}
              </button>
            </td>
            <td class="text-sm">
              <template v-if="gw.model">
                {{ gw.model }} · RouterOS {{ gw.routeros_version }}
                <div class="text-xs" style="color: var(--muted)">
                  {{ t('gateways.serial') }} {{ gw.serial }}
                  <template v-if="upSince(gw)">
                    · {{ t('gateways.up_since', { date: fmt(upSince(gw)!) }) }}
                  </template>
                </div>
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
                <RowMenu :label="t('gateways.more_actions', { name: gw.name })" :items="menuItems(gw)" />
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
        <!-- Abierto si el gateway ya tiene algo fuera de lo predeterminado. -->
        <details :open="form.heartbeat_interval != null">
          <summary class="text-sm font-medium cursor-pointer" style="color: var(--muted)">{{ t('gateways.advanced') }}</summary>
          <div class="field-row mt-3">
            <label for="gw-heartbeat" class="text-sm font-medium" style="color: var(--muted)">{{ t('gateways.heartbeat_interval') }}</label>
            <select id="gw-heartbeat" v-model="form.heartbeat_interval" class="field">
              <option :value="null">{{ defaultInterval ? t('gateways.heartbeat_default', { value: intervalLabel(defaultInterval) }) : t('gateways.heartbeat_default_plain') }}</option>
              <option v-for="s in HEARTBEAT_INTERVALS" :key="s" :value="s">{{ intervalLabel(s) }}</option>
            </select>
            <p class="text-xs" style="color: var(--muted)">{{ t('gateways.heartbeat_hint') }}</p>
          </div>
        </details>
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
    />

    <!-- Por qué no hay túnel con IsardVDI -->
    <GatewayTunnelDiagnosis
      v-if="tunnelGateway?.tunnel_diagnosis"
      :gateway="tunnelGateway"
      :diagnosis="tunnelGateway.tunnel_diagnosis"
      @close="tunnelFor = null"
      @open-isard="openIsardFromTunnel"
    />

    <!-- Acceso de administración (contraseña custodiada) -->
    <GatewayAdminAccess v-if="adminGateway" :gateway="adminGateway" @close="adminFor = null" />

    <!-- Acciones remotas (reiniciar, reintentar, registro) -->
    <GatewayRemoteActions v-if="actionsGateway" :gateway="actionsGateway" @close="actionsFor = null" />

    <!-- Copias de la configuración y cambios manuales -->
    <GatewayBackups v-if="backupsGateway" :gateway="backupsGateway" @close="backupsFor = null" />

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
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import {
  createGateway,
  deleteGateway,
  listGateways,
  renewGatewayEnrollment,
  updateGateway,
} from '@/api/gateways'
import { listCenters } from '@/api/trainingCenters'
import type {
  Gateway,
  GatewayEnrollment,
  GatewayInput,
  GatewayTunnelDiagnosis as TunnelDiagnosis,
  ManagedTrainingCenter,
} from '@/types'
import { queryKeys } from '@/queries/keys'
import { apiErrorMessage } from '@/utils/apiError'
import { formatMadridDateTime } from '@/utils/datetime'
import { endpointParts, gatewayHealth } from '@/utils/gatewayHealth'
import GatewayAdminAccess from './GatewayAdminAccess.vue'
import GatewayBackups from './GatewayBackups.vue'
import GatewayIsardSetup from './GatewayIsardSetup.vue'
import GatewayRemoteActions from './GatewayRemoteActions.vue'
import GatewayStatusBadge from './GatewayStatusBadge.vue'
import GatewayTunnelDiagnosis from './GatewayTunnelDiagnosis.vue'
import LoadingSpinner from './LoadingSpinner.vue'
import ModalShell from './ModalShell.vue'
import RowMenu, { type RowMenuItem } from './RowMenu.vue'

const { t, locale } = useI18n()

const enrollment = ref<GatewayEnrollment | null>(null)
const isardFor = ref<Gateway | null>(null)
// Por id: así la ficha muestra los datos recargados (p. ej. la última consulta).
const adminFor = ref<string | null>(null)
const adminGateway = computed(() => gateways.value.find((g) => g.id === adminFor.value) ?? null)
const actionsFor = ref<string | null>(null)
const actionsGateway = computed(() => gateways.value.find((g) => g.id === actionsFor.value) ?? null)
const backupsFor = ref<string | null>(null)
const backupsGateway = computed(() => gateways.value.find((g) => g.id === backupsFor.value) ?? null)

const tunnelFor = ref<string | null>(null)
const tunnelGateway = computed(() => gateways.value.find((g) => g.id === tunnelFor.value) ?? null)

const health = (gw: Gateway) => gatewayHealth(gw)

function tunnelCause(diagnosis: TunnelDiagnosis): string {
  return t(`gateways.tunnel.cause.${diagnosis.cause}`, endpointParts(diagnosis.endpoint))
}

function openIsardFromTunnel() {
  isardFor.value = tunnelGateway.value
  tunnelFor.value = null
}

// El motivo del fallo, sin la versión de la configuración que lo precede.
function configError(gw: Gateway): string {
  const error = (gw.config_error ?? '').replace(/^[0-9a-f]+: /, '')
  return gw.config_state === 'FAILED' ? t('gateways.config_failed', { error }) : error
}

function menuItems(gw: Gateway): RowMenuItem[] {
  return [
    { label: t('gateways.isard_menu'), action: () => (isardFor.value = gw) },
    { label: t('gateways.admin_access'), action: () => (adminFor.value = gw.id) },
    { label: t('gateways.actions'), action: () => (actionsFor.value = gw.id) },
    { label: t('gateways.backups'), action: () => (backupsFor.value = gw.id) },
    { label: t('gateways.new_code'), action: () => void handleRenew(gw) },
    { label: t('common.delete'), danger: true, action: () => void destroy(gw.id) },
  ]
}
const copied = ref(false)

const queryClient = useQueryClient()
const { data, isPending: loading, error: queryError } = useQuery({
  queryKey: queryKeys.adminGateways,
  queryFn: listGateways,
})
const gateways = computed<Gateway[]>(() => data.value ?? [])
const saving = ref(false)
const actionError = ref<string | null>(null)
const error = computed(
  () => actionError.value ?? (queryError.value ? apiErrorMessage(queryError.value, t('common.error_generic')) : null),
)
const success = ref<string | null>(null)

function reload(): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: queryKeys.gateways })
}

async function save(id: string | null, dto: GatewayInput): Promise<boolean> {
  saving.value = true
  actionError.value = null
  try {
    if (id) {
      await updateGateway(id, dto)
      success.value = t('gateways.updated')
    } else {
      // La respuesta trae el código de alta, que se muestra una sola vez.
      enrollment.value = await createGateway(dto)
      success.value = t('gateways.created')
    }
    await reload()
    return true
  } catch (e: unknown) {
    actionError.value = apiErrorMessage(e, t('common.error_generic'))
    return false
  } finally {
    saving.value = false
  }
}

async function destroy(id: string): Promise<void> {
  if (!confirm(t('gateways.confirm_delete'))) return
  actionError.value = null
  try {
    await deleteGateway(id)
    success.value = t('gateways.deleted')
    await reload()
  } catch (e: unknown) {
    actionError.value = apiErrorMessage(e, t('common.error_generic'))
  }
}

const centers = ref<ManagedTrainingCenter[]>([])
const formOpen = ref(false)
const editing = ref<Gateway | null>(null)
const form = ref<GatewayInput>({ name: '', training_center_id: null, heartbeat_interval: null })

// Intervalos de heartbeat que se pueden elegir (los mismos que acepta la API).
const HEARTBEAT_INTERVALS = [30, 60, 120, 300] as const
// El global lo trae cada gateway; sin ninguno en la lista, no se conoce.
const defaultInterval = computed(() => gateways.value[0]?.heartbeat_interval_default ?? null)

function intervalLabel(seconds: number | null): string {
  if (seconds == null) return ''
  return seconds < 60 || seconds % 60 !== 0
    ? t('gateways.seconds', { n: seconds }, seconds)
    : t('gateways.minutes', { n: seconds / 60 }, seconds / 60)
}

function fmt(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { dateStyle: 'short', timeStyle: 'short' })
}

// Hora de arranque, que no cambia mientras sigue encendido: así no hay que
// actualizarla con cada heartbeat (que no genera eventos). Sin conexión no se sabe.
function upSince(gw: Gateway): string | null {
  if (gw.connection === 'OFFLINE' || !gw.last_seen_at || gw.uptime_seconds === null) return null
  return new Date(Date.parse(gw.last_seen_at) - gw.uptime_seconds * 1000).toISOString()
}

async function loadCenters() {
  try {
    centers.value = await listCenters()
  } catch (e: unknown) {
    actionError.value = apiErrorMessage(e, t('common.error_generic'))
  }
}

function openCreate() {
  editing.value = null
  form.value = { name: '', training_center_id: null, heartbeat_interval: null }
  formOpen.value = true
  void loadCenters()
}

function openEdit(gw: Gateway) {
  editing.value = gw
  form.value = { name: gw.name, training_center_id: gw.training_center_id, heartbeat_interval: gw.heartbeat_interval }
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
  actionError.value = null
  try {
    enrollment.value = await renewGatewayEnrollment(gw.id)
    await reload()
  } catch (e: unknown) {
    actionError.value = apiErrorMessage(e, t('common.error_generic'))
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
</script>
