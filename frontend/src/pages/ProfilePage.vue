<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('profile.title') }}</h1>
      <ProfileForms />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import ProfileForms from '@/components/ProfileForms.vue'

const { t } = useI18n()
</script>
