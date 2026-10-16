<template>
  <div style="min-height:100vh;display:flex;align-items:center;justify-content:center;background:var(--bg,#f5efe2)">
    <div style="width:100%;max-width:26rem;padding:1rem">

      <div style="text-align:center;margin-bottom:2rem">
        <a
          :href="`/${localeCode}`"
          style="font-family:var(--font-display);font-weight:700;font-size:1.5rem;color:var(--brand,#b54420);text-decoration:none"
        >Remaket</a>
        <p style="font-size:.875rem;margin:.25rem 0 0;color:var(--muted,#3e4a54)">{{ t('brand_tag') }}</p>
      </div>

      <div class="panel">
        <h1 style="font-family:var(--font-display);font-weight:700;font-size:1.5rem;text-align:center;margin:0 0 1.5rem">
          {{ t('login.title') }}
        </h1>
        <LoginForm />
      </div>

      <div style="text-align:center;margin-top:1rem">
        <LanguageSwitcher />
      </div>

    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import LoginForm from '@/components/LoginForm.vue'
import LanguageSwitcher from '@/components/LanguageSwitcher.vue'

const { t, locale } = useI18n()
const localeCode = computed(() => (locale.value as string).toLowerCase())
</script>
