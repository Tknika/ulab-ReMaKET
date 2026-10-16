<template>
  <div class="lang-switcher">
    <button
      v-for="loc in locales"
      :key="loc"
      class="text-xs font-semibold px-2 py-1 rounded-lg transition-all duration-150"
      :class="loc === currentLocale
        ? 'bg-[var(--brand)] text-white'
        : 'text-[var(--muted)] hover:bg-[var(--surface)]'"
      @click="setLocale(loc)"
    >
      {{ loc.toUpperCase() }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { useLocale } from '@/composables/useLocale'

const { currentLocale, locales, setLocale } = useLocale()
</script>
