<template>
  <div class="flex items-center gap-2 flex-wrap">
    <span class="text-xs font-medium" style="color: var(--muted); min-width: 16rem">{{ label }}</span>
    <code class="hint-box font-mono" style="padding: 0.25rem 0.5rem">{{ value }}</code>
    <button type="button" class="button-secondary text-xs px-2 py-1" @click="copy">
      {{ copied ? t('gateways.copied') : t('gateways.copy_value') }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps<{ label: string; value: string }>()
const { t } = useI18n()
const copied = ref(false)

async function copy() {
  try {
    await navigator.clipboard.writeText(props.value)
    copied.value = true
    setTimeout(() => (copied.value = false), 2000)
  } catch {
    // Sin permiso de portapapeles: el valor sigue visible para copiarlo a mano.
  }
}
</script>
