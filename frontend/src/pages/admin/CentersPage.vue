<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('centers.title') }}</h1>
      <AdminCentersManagement />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AdminCentersManagement from '@/components/AdminCentersManagement.vue'

const { t } = useI18n()
</script>
