<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('backups.title') }}</h1>
      <AdminBackups />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AdminBackups from '@/components/AdminBackups.vue'

const { t } = useI18n()
</script>
