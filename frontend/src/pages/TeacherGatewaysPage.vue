<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('gateways.center_title') }}</h1>
      <TeacherGatewaysManagement />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import TeacherGatewaysManagement from '@/components/TeacherGatewaysManagement.vue'

const { t } = useI18n()
</script>
