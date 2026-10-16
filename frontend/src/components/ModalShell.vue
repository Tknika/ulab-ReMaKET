<template>
  <Teleport to="body">
    <div class="modal-shell" @click.self="$emit('close')">
      <div
        class="bg-[var(--surface-strong)] rounded-2xl p-6 w-full shadow-2xl"
        :style="{ maxWidth: maxWidth }"
      >
        <div v-if="title" class="flex items-center justify-between mb-4">
          <h2 class="text-xl font-bold" style="font-family: var(--font-display)">{{ title }}</h2>
          <button class="btn-icon" @click="$emit('close')" aria-label="Close">
            <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <div style="max-height: calc(100vh - 10rem); overflow-y: auto; padding-right: 0.25rem">
          <slot />
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
defineProps<{
  title?: string
  maxWidth?: string
}>()

defineEmits<{
  close: []
}>()
</script>
