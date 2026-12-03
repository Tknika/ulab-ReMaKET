<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('gateways.title') }}</h1>
      <AdminGatewaysManagement />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AdminGatewaysManagement from '@/components/AdminGatewaysManagement.vue'

const { t } = useI18n()
</script>
