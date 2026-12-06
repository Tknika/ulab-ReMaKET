<template>
  <div class="stack">
    <div v-if="error" class="alert">{{ error }}</div>
    <div v-if="success" class="alert-success">{{ success }}</div>

    <!-- Profile form -->
    <div class="panel stack">
      <h2 class="font-bold text-lg" style="font-family: var(--font-display)">{{ t('profile.edit_title') }}</h2>
      <form class="form-grid" @submit.prevent="saveProfile">
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('profile.first_name') }}</label>
          <input v-model="profileForm.first_name" type="text" class="field" required />
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('profile.last_name') }}</label>
          <input v-model="profileForm.last_name" type="text" class="field" required />
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('profile.locale') }}</label>
          <select v-model="profileForm.locale" class="field">
            <option value="ES">Castellano</option>
            <option value="EU">Euskera</option>
            <option value="EN">English</option>
          </select>
        </div>
        <div class="flex items-end">
          <button type="submit" class="button-primary" :disabled="profileLoading">
            {{ profileLoading ? t('common.saving') : t('common.save') }}
          </button>
        </div>
      </form>
    </div>

    <!-- Password form -->
    <div class="panel stack">
      <h2 class="font-bold text-lg" style="font-family: var(--font-display)">{{ t('profile.change_password') }}</h2>
      <p v-if="isImpersonating" class="alert">{{ t('impersonation.password_blocked') }}</p>
      <form v-else class="stack" style="max-width: 28rem" @submit.prevent="savePassword">
        <p class="text-xs" style="color: var(--muted); background: var(--line); padding: 0.5rem 0.75rem; border-radius: 0.375rem;">
          {{ t('password_policy.hint') }}
        </p>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('profile.current_password') }}</label>
          <PasswordInput v-model="passwordForm.current_password" autocomplete="current-password" :required="true" />
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('profile.new_password') }}</label>
          <PasswordInput v-model="passwordForm.new_password" autocomplete="new-password" :required="true" />
        </div>
        <button type="submit" class="button-primary" :disabled="passwordLoading">
          {{ passwordLoading ? t('common.saving') : t('profile.update_password') }}
        </button>
      </form>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useAuth } from '@/composables/useAuth'
import { updateProfile, changePassword } from '@/api/users'
import type { Language } from '@/types'
import PasswordInput from './PasswordInput.vue'
import { validatePassword } from '@/utils/password'
import { apiErrorMessage } from '@/utils/apiError'

const { t } = useI18n()
const { user, fetchMe, isImpersonating } = useAuth()

const error = ref<string | null>(null)
const success = ref<string | null>(null)
const profileLoading = ref(false)
const passwordLoading = ref(false)

const profileForm = ref({ first_name: '', last_name: '', locale: 'ES' as Language })
const passwordForm = ref({ current_password: '', new_password: '' })

onMounted(() => {
  if (user.value) {
    profileForm.value.first_name = user.value.first_name
    profileForm.value.last_name = user.value.last_name
    profileForm.value.locale = user.value.locale
  }
})

async function saveProfile() {
  profileLoading.value = true
  error.value = null
  success.value = null
  try {
    await updateProfile(profileForm.value)
    await fetchMe()
    success.value = t('profile.save_success')
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    profileLoading.value = false
  }
}

async function savePassword() {
  const policyError = validatePassword(passwordForm.value.new_password)
  if (policyError) {
    error.value = t(policyError)
    return
  }
  passwordLoading.value = true
  error.value = null
  success.value = null
  try {
    await changePassword(passwordForm.value)
    passwordForm.value = { current_password: '', new_password: '' }
    success.value = t('profile.password_success')
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    passwordLoading.value = false
  }
}
</script>
