<template>
  <button :type="type" :class="buttonClass" :disabled="loading || disabled">
    <LoadingSpinner v-if="loading" :size="16" />
    <span v-else><slot /></span>
  </button>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import LoadingSpinner from '../LoadingSpinner.vue'

const props = withDefaults(
  defineProps<{
    loading?: boolean
    disabled?: boolean
    type?: 'button' | 'submit'
    variant?: 'primary' | 'secondary' | 'danger' | 'login'
  }>(),
  { type: 'button', variant: 'primary' }
)

const BUTTON_CLASSES = {
  primary: 'button-primary',
  secondary: 'button-secondary',
  danger: 'button-danger',
  login: 'button-login',
} as const

const buttonClass = computed(() => BUTTON_CLASSES[props.variant])
</script>
