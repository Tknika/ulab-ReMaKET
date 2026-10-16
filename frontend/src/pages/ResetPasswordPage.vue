<template>
  <div class="min-h-screen flex items-center justify-center" style="background: var(--bg)">
    <div class="panel stack" style="width: 100%; max-width: 24rem;">
      <h1 class="font-bold text-2xl" style="font-family: var(--font-display); color: var(--brand)">
        {{ t('reset_password.title') }}
      </h1>

      <div v-if="success" class="stack">
        <div class="alert-success">{{ t('reset_password.success') }}</div>
        <router-link :to="`/${locale}/login`" class="button-primary text-center" style="text-decoration: none;">
          {{ t('reset_password.go_login') }}
        </router-link>
      </div>

      <template v-else>
        <p class="text-sm" style="color: var(--muted)">{{ t('reset_password.subtitle') }}</p>
        <p class="text-xs" style="color: var(--muted); background: var(--line); padding: 0.5rem 0.75rem; border-radius: 0.375rem;">
          {{ t('password_policy.hint') }}
        </p>
        <div v-if="error" class="alert">{{ error }}</div>

        <form class="stack" @submit.prevent="handleSubmit">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">
              {{ t('reset_password.new_password') }}
            </label>
            <PasswordInput v-model="newPassword" autocomplete="new-password" :required="true" />
          </div>
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">
              {{ t('reset_password.confirm_password') }}
            </label>
            <PasswordInput v-model="confirmPassword" autocomplete="new-password" :required="true" />
          </div>
          <button type="submit" class="button-primary" :disabled="loading">
            <span v-if="loading" class="inline-block w-4 h-4 border-2 border-white border-r-transparent rounded-full animate-spin" />
            <span v-else>{{ t('reset_password.submit') }}</span>
          </button>
        </form>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { resetPassword } from '@/api/auth'
import PasswordInput from '@/components/PasswordInput.vue'
import { validatePassword } from '@/utils/password'
import { apiErrorMessage } from '@/utils/apiError'

const { t } = useI18n()
const route = useRoute()

const locale = (route.params.locale as string) ?? 'es'
const token = (route.query.token as string) ?? ''

const newPassword = ref('')
const confirmPassword = ref('')
const loading = ref(false)
const error = ref<string | null>(null)
const success = ref(false)

async function handleSubmit() {
  const policyError = validatePassword(newPassword.value)
  if (policyError) {
    error.value = t(policyError)
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    error.value = t('reset_password.passwords_mismatch')
    return
  }
  if (!token) {
    error.value = t('reset_password.invalid_token')
    return
  }
  loading.value = true
  error.value = null
  try {
    await resetPassword({ token, new_password: newPassword.value })
    success.value = true
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('reset_password.invalid_token'))
  } finally {
    loading.value = false
  }
}
</script>
