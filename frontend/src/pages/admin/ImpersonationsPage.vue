<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('impersonations.title') }}</h1>
      <AdminImpersonations />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AdminImpersonations from '@/components/AdminImpersonations.vue'

const { t } = useI18n()
</script>
