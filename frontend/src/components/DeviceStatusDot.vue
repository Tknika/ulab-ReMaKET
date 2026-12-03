<template>
  <span class="inline-flex items-center gap-1.5" :title="label">
    <span class="inline-block h-2.5 w-2.5 rounded-full shrink-0" :style="{ background: color }" aria-hidden="true" />
    <span :class="labelVisible ? 'text-xs' : 'sr-only'">{{ label }}</span>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

// Estado de un equipo de la maqueta según el ping del gateway (null: sin datos recientes).
// El texto va siempre (visible o para lectores de pantalla): el color no es la única pista.
const props = withDefaults(defineProps<{ reachable: boolean | null | undefined; labelVisible?: boolean }>(), {
  labelVisible: false,
})
const { t } = useI18n()

const color = computed(() =>
  props.reachable === true ? '#16a34a' : props.reachable === false ? '#dc2626' : '#9ca3af',
)
const label = computed(() =>
  props.reachable === true
    ? t('network.device_up')
    : props.reachable === false
      ? t('network.device_down')
      : t('network.device_unknown'),
)
</script>
