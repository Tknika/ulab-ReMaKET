<template>
  <span class="inline-flex items-center gap-2" :data-health="health">
    <span
      class="inline-block h-2.5 w-2.5 rounded-full shrink-0"
      :style="{ background: PALETTE[level][0], boxShadow: `0 0 0 3px ${PALETTE[level][1]}` }"
      aria-hidden="true"
    />
    <span class="text-sm font-medium">{{ t(`gateways.health.${health}`) }}</span>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { HEALTH_LEVEL, type HealthInput, type HealthLevel, gatewayHealth } from '@/utils/gatewayHealth'

// Un solo estado por gateway (ver utils/gatewayHealth.ts), con un punto de color. El texto
// va siempre: el color no es la única pista.
const props = defineProps<{ status: HealthInput }>()

const { t } = useI18n()

const PALETTE: Record<HealthLevel, [string, string]> = {
  ok: ['#16a34a', '#dcfce7'],
  warn: ['#d97706', '#fef3c7'],
  danger: ['#dc2626', '#fee2e2'],
  neutral: ['#9ca3af', '#f3f4f6'],
}

const health = computed(() => gatewayHealth(props.status))
const level = computed(() => HEALTH_LEVEL[health.value])
</script>
