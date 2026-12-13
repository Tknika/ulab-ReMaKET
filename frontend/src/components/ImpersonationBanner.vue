<template>
  <template v-if="isImpersonating && user">
    <!-- Hueco del mismo alto que el aviso, para que no tape el final de la página. -->
    <div class="h-14" aria-hidden="true" />
    <div
      class="fixed inset-x-0 bottom-0 z-50 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 px-4 py-3 text-sm text-white shadow-lg"
      style="background: #b45309"
      role="status"
    >
      <span>
        <strong>{{ t('impersonation.acting_as', { name: `${user.first_name} ${user.last_name}` }) }}</strong>
        · {{ t(`users.role_${user.role.toLowerCase()}`) }}
        <template v-if="until"> · {{ t('impersonation.until', { time: until }) }}</template>
        <template v-if="impersonationReadOnly"> · {{ t('impersonation.read_only') }}</template>
      </span>
      <button
        type="button"
        class="rounded-lg bg-white px-3 py-1 font-semibold text-[#b45309] hover:bg-amber-50 disabled:opacity-60"
        :disabled="leaving"
        @click="leave"
      >
        {{ t('impersonation.stop') }}
      </button>
    </div>
  </template>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { useAuth } from '@/composables/useAuth'
import { useLocale } from '@/composables/useLocale'
import { formatMadridTime } from '@/utils/datetime'

const { t } = useI18n()
const router = useRouter()
const { user, isImpersonating, impersonationExpiresAt, impersonationReadOnly, stopImpersonation } = useAuth()
const { currentLocale } = useLocale()

const leaving = ref(false)
const until = computed(() =>
  impersonationExpiresAt.value ? formatMadridTime(impersonationExpiresAt.value, currentLocale.value) : null,
)

async function leave(): Promise<void> {
  leaving.value = true
  try {
    const returnTo = await stopImpersonation()
    await router.push(`/${currentLocale.value}/${returnTo ?? 'admin/users'}`)
  } finally {
    leaving.value = false
  }
}
</script>
