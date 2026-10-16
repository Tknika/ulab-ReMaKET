<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('users.title') }}</h1>
      <AdminUsersManagement />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AdminUsersManagement from '@/components/AdminUsersManagement.vue'

const { t } = useI18n()
</script>
