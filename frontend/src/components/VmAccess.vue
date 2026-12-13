<template>
  <div v-if="vm && vm.status !== 'ended'" class="vm-access">
    <a
      v-if="vm.status === 'ready' && vm.access_url"
      :href="vm.access_url"
      target="_blank"
      rel="noopener noreferrer"
      class="button-access vm-access__open"
    >
      {{ t(forTeacher ? 'vm_access.open_teacher' : 'vm_access.open') }}
    </a>
    <StatusBadge v-else :variant="variant" :label="label" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ReservationVmInfo } from '@/types'
import { formatMadridDateTime, formatMadridTime, toMadridDateStr } from '@/utils/datetime'
import StatusBadge from './base/StatusBadge.vue'

const props = withDefaults(
  defineProps<{
    vm?: ReservationVmInfo | null
    /** El profesorado ve el enlace del alumno para poder ayudarle. */
    forTeacher?: boolean
  }>(),
  { vm: null, forTeacher: false },
)

const { t, locale } = useI18n()

// Nunca se anuncia una hora ya pasada (p. ej. al reservar una franja ya
// empezada, o si la página sigue abierta cuando llega la hora): el acceso se
// está abriendo y el mensaje lo dice sin hora.
const accessFrom = computed(() => {
  const from = props.vm?.access_from
  return from && new Date(from).getTime() > Date.now() ? from : null
})

const time = computed(() => (accessFrom.value ? formatMadridTime(accessFrom.value, locale.value) : ''))

// Si la hora de acceso no es de hoy, el mensaje lleva también el día: sin él,
// «a partir de las 22:04» de mañana parece una hora ya pasada.
const date = computed(() => {
  const from = accessFrom.value
  if (!from || toMadridDateStr(from) === toMadridDateStr(new Date().toISOString())) return ''
  return formatMadridDateTime(from, locale.value, { weekday: 'long', day: 'numeric', month: 'long' })
})

// Gris mientras solo hay una hora por delante; ámbar desde que es la hora de
// prepararla (``queued``, y ``preparing`` cuando ``isard-worker`` está en ello).
const variant = computed(() => {
  const status = props.vm?.status
  if (status === 'failed') return 'danger'
  return status === 'scheduled' && accessFrom.value ? 'neutral' : 'warn'
})

// ``scheduled`` sin hora por delante es una reserva que la página tenía
// cargada cuando llegó la hora: ya toca prepararla, pero hasta que el worker
// cree la máquina no se dice que se está preparando.
const label = computed(() => {
  const status = props.vm?.status
  if (status === 'failed') return t('vm_access.failed')
  const key = status === 'queued' || status === 'preparing' || status === 'waiting' ? status : accessFrom.value ? 'scheduled' : 'queued'
  if (!accessFrom.value) return t(`vm_access.${key}_now`)
  return date.value
    ? t(`vm_access.${key}_on_day`, { date: date.value, time: time.value })
    : t(`vm_access.${key}`, { time: time.value })
})
</script>

<style scoped>
.vm-access {
  display: flex;
  align-items: center;
}
.vm-access__open {
  white-space: nowrap;
}
</style>
