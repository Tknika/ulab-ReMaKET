<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('statistics.title') }}</h1>
      <AdminManagement />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AdminManagement from '@/components/AdminManagement.vue'

const { t } = useI18n()
</script>
