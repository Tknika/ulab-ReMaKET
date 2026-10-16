<template>
  <Teleport to="body">
    <!-- Sin @click.self para que no se pueda cerrar haciendo click fuera -->
    <div class="modal-shell" style="z-index: 9999;">
      <div class="bg-[var(--surface-strong)] rounded-2xl p-6 w-full shadow-2xl" style="max-width: 28rem; margin-top: 4rem;">
        <div class="stack" style="gap: 0.25rem;">
          <h2 class="font-bold text-xl" style="font-family: var(--font-display)">
            {{ t('force_change_password.title') }}
          </h2>
          <p class="text-sm" style="color: var(--muted)">
            {{ t('force_change_password.subtitle') }}
          </p>
          <p class="text-xs" style="color: var(--muted); background: var(--line); padding: 0.5rem 0.75rem; border-radius: 0.375rem;">
            {{ t('password_policy.hint') }}
          </p>
        </div>

        <div v-if="error" class="alert" style="margin-top: 1rem;">{{ error }}</div>

        <form class="stack" style="margin-top: 1rem;" @submit.prevent="handleSubmit">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">
              {{ t('force_change_password.new_password') }}
            </label>
            <PasswordInput
              v-model="newPassword"
              autocomplete="new-password"
              :required="true"
            />
          </div>
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">
              {{ t('force_change_password.confirm_password') }}
            </label>
            <PasswordInput
              v-model="confirmPassword"
              autocomplete="new-password"
              :required="true"
            />
          </div>
          <button type="submit" class="button-primary" :disabled="loading">
            <span v-if="loading" class="inline-block w-4 h-4 border-2 border-white border-r-transparent rounded-full animate-spin" />
            <span v-else>{{ t('force_change_password.submit') }}</span>
          </button>
        </form>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { forceChangePassword } from '@/api/users'
import { useAuth } from '@/composables/useAuth'
import PasswordInput from './PasswordInput.vue'
import { validatePassword } from '@/utils/password'
import { apiErrorMessage } from '@/utils/apiError'

const { t } = useI18n()
const { fetchMe } = useAuth()

const newPassword = ref('')
const confirmPassword = ref('')
const loading = ref(false)
const error = ref<string | null>(null)

async function handleSubmit() {
  const policyError = validatePassword(newPassword.value)
  if (policyError) {
    error.value = t(policyError)
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    error.value = t('force_change_password.passwords_mismatch')
    return
  }
  loading.value = true
  error.value = null
  try {
    await forceChangePassword({ new_password: newPassword.value })
    await fetchMe()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    loading.value = false
  }
}
</script>
