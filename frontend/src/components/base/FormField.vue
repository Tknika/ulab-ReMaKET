<template>
  <div class="stack" style="gap: 0.5rem">
    <div v-if="label || $slots.label" class="flex items-center justify-between">
      <label class="text-sm font-medium" style="color: var(--muted)" :for="inputId">
        <slot name="label">{{ label }}</slot>
      </label>
      <slot name="label-action" />
    </div>
    <slot />
    <p v-if="hint" class="text-xs" style="color: var(--muted)">{{ hint }}</p>
  </div>
</template>

<script setup lang="ts">
defineProps<{
  label?: string
  hint?: string
  inputId?: string
}>()
</script>
