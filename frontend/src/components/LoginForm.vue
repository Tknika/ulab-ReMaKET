<template>
  <div class="stack">
    <!-- Header login form -->
    <div v-if="error" class="alert" role="alert">{{ error }}</div>

    <form class="stack" @submit.prevent="handleSubmit">
      <div class="stack" style="gap: 0.5rem">
        <label class="text-sm font-medium" style="color: var(--muted)" for="login-email">
          {{ t('login.email') }}
        </label>
        <input
          id="login-email"
          v-model="email"
          type="email"
          class="field"
          :placeholder="t('login.email_placeholder')"
          autocomplete="email"
          required
        />
      </div>

      <div class="stack" style="gap: 0.5rem">
        <div class="flex items-center justify-between">
          <label class="text-sm font-medium" style="color: var(--muted)" for="login-password">
            {{ t('login.password') }}
          </label>
          <button
            type="button"
            class="text-sm font-medium"
            style="color: var(--brand); background: none; border: none; padding: 0; cursor: pointer;"
            @click="showForgot = true"
          >
            {{ t('login.forgot_password') }}
          </button>
        </div>
        <PasswordInput
          id="login-password"
          v-model="password"
          :placeholder="t('login.password_placeholder')"
          autocomplete="current-password"
          :required="true"
        />
      </div>

      <button type="submit" class="button-login" :disabled="loading">
        <span v-if="loading" class="inline-block w-4 h-4 border-2 border-white border-r-transparent rounded-full animate-spin" />
        <span v-else>{{ t('login.submit') }}</span>
      </button>
    </form>

    <!-- Forgot password modal -->
    <ModalShell v-if="showForgot" :title="t('login.forgot_title')" @close="showForgot = false">
      <div class="stack">
        <p class="text-sm" style="color: var(--muted)">{{ t('login.forgot_subtitle') }}</p>
        <div v-if="forgotError" class="alert">{{ forgotError }}</div>
        <div v-if="forgotSuccess" class="alert-success">{{ forgotSuccess }}</div>
        <form v-if="!forgotSuccess" class="stack" @submit.prevent="handleForgot">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('login.email') }}</label>
            <input v-model="forgotEmail" type="email" class="field" required />
          </div>
          <div class="flex gap-3 justify-end">
            <button type="button" class="button-secondary" @click="showForgot = false">{{ t('common.cancel') }}</button>
            <button type="submit" class="button-primary" :disabled="forgotLoading">
              {{ forgotLoading ? t('common.loading') : t('login.forgot_submit') }}
            </button>
          </div>
        </form>
      </div>
    </ModalShell>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useAuth } from '@/composables/useAuth'
import { useRouter } from 'vue-router'
import { useLocale } from '@/composables/useLocale'
import { forgotPassword } from '@/api/auth'
import { apiErrorMessage } from '@/utils/apiError'
import PasswordInput from './PasswordInput.vue'
import ModalShell from './ModalShell.vue'

const emit = defineEmits<{
  success: []
}>()

const { t } = useI18n()
const { login } = useAuth()
const router = useRouter()
const { currentLocale } = useLocale()

const email = ref('')
const password = ref('')
const loading = ref(false)
const error = ref<string | null>(null)

const showForgot = ref(false)
const forgotEmail = ref('')
const forgotLoading = ref(false)
const forgotError = ref<string | null>(null)
const forgotSuccess = ref<string | null>(null)

async function handleSubmit() {
  loading.value = true
  error.value = null
  try {
    await login({ email: email.value, password: password.value })
    emit('success')
    router.push(`/${currentLocale.value}/dashboard`)
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('login.error_invalid'))
  } finally {
    loading.value = false
  }
}

async function handleForgot() {
  forgotLoading.value = true
  forgotError.value = null
  try {
    await forgotPassword({ email: forgotEmail.value })
    forgotSuccess.value = t('login.forgot_sent')
  } catch (e: unknown) {
    forgotError.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    forgotLoading.value = false
  }
}
</script>
