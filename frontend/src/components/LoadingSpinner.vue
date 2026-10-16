<template>
  <div
    class="inline-block animate-spin rounded-full border-4 border-solid border-current border-r-transparent"
    :style="{ width: size + 'px', height: size + 'px' }"
    role="status"
    aria-label="Loading"
  />
</template>

<script setup lang="ts">
defineProps<{
  size?: number
}>()
</script>
