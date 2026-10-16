<template>
  <span class="badge" :class="`badge--${variant}`">
    <slot>{{ label }}</slot>
  </span>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    variant?: 'ok' | 'warn' | 'danger' | 'neutral'
    label?: string
  }>(),
  { variant: 'neutral' }
)
</script>
