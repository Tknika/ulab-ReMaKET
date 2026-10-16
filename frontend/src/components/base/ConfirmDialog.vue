<template>
  <ModalShell v-if="open" :title="title" @close="emit('cancel')">
    <div class="stack">
      <p class="text-sm" style="color: var(--muted)">{{ message }}</p>
      <div class="flex gap-3 justify-end">
        <button type="button" class="button-secondary" @click="emit('cancel')">
          {{ cancelLabel ?? t('common.cancel') }}
        </button>
        <button type="button" class="button-danger" @click="emit('confirm')">
          {{ confirmLabel ?? t('common.confirm') }}
        </button>
      </div>
    </div>
  </ModalShell>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import ModalShell from '../ModalShell.vue'

defineProps<{
  open: boolean
  title: string
  message: string
  confirmLabel?: string
  cancelLabel?: string
}>()

const emit = defineEmits<{
  confirm: []
  cancel: []
}>()

const { t } = useI18n()
</script>
