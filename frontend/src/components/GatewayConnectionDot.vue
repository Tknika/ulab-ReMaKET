<template>
  <span class="inline-flex items-center gap-2" :title="title">
    <span
      class="inline-block h-3 w-3 rounded-full shrink-0"
      :style="{ background: color, boxShadow: `0 0 0 3px ${halo}` }"
      aria-hidden="true"
    />
    <span :class="labelVisible ? 'text-sm' : 'sr-only'">{{ t(`gateways.connection.${connection}`) }}</span>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { GatewayConnection } from '@/types'
import { formatMadridDateTime } from '@/utils/datetime'

const props = withDefaults(
  defineProps<{ connection: GatewayConnection; lastSeenAt?: string | null; labelVisible?: boolean }>(),
  { lastSeenAt: null, labelVisible: false },
)

const { t, locale } = useI18n()

// Verde en línea, rojo sin conexión, gris pendiente de alta. El texto va siempre
// (visible o solo para lectores de pantalla): el color no es la única pista.
const PALETTE: Record<GatewayConnection, [string, string]> = {
  ONLINE: ['#16a34a', '#dcfce7'],
  OFFLINE: ['#dc2626', '#fee2e2'],
  PENDING: ['#9ca3af', '#f3f4f6'],
}
const color = computed(() => PALETTE[props.connection][0])
const halo = computed(() => PALETTE[props.connection][1])

const title = computed(() =>
  props.lastSeenAt
    ? `${t(`gateways.connection.${props.connection}`)} · ${t('gateways.last_seen_at', {
        date: formatMadridDateTime(props.lastSeenAt, locale.value, { dateStyle: 'short', timeStyle: 'short' }),
      })}`
    : t(`gateways.connection.${props.connection}`),
)
</script>
