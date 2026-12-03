<template>
  <span class="inline-flex flex-wrap items-center gap-1.5">
    <span :class="['badge', connectionClass]" :title="lastSeenTitle">
      {{ t(`gateways.connection.${status.connection}`) }}
    </span>
    <span v-if="showTunnel" :class="['badge', tunnelClass]">
      {{ t(`gateways.tunnel_state.${status.tunnel}`) }}
    </span>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { GatewayStatus } from '@/types'
import { formatMadridDateTime } from '@/utils/datetime'

const props = defineProps<{ status: GatewayStatus }>()

const { t, locale } = useI18n()

const connectionClass = computed(
  () =>
    ({ ONLINE: 'badge--ok', OFFLINE: 'badge--danger', PENDING: 'badge--neutral' })[
      props.status.connection
    ],
)

const tunnelClass = computed(
  () =>
    ({
      UP: 'badge--ok',
      DOWN: 'badge--danger',
      NOT_CONFIGURED: 'badge--warn',
      UNKNOWN: 'badge--neutral',
    })[props.status.tunnel],
)

// El estado del túnel solo tiene sentido si el gateway está informando.
const showTunnel = computed(() => props.status.connection === 'ONLINE')

const lastSeenTitle = computed(() =>
  props.status.last_seen_at
    ? t('gateways.last_seen_at', {
        date: formatMadridDateTime(props.status.last_seen_at, locale.value),
      })
    : t('gateways.never_seen'),
)
</script>
