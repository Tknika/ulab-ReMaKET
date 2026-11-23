<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('profile.title') }}</h1>
      <ProfileForms />
      <LinkedAccounts />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import ProfileForms from '@/components/ProfileForms.vue'
import LinkedAccounts from '@/components/LinkedAccounts.vue'

const { t } = useI18n()
</script>
