<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('students.title') }}</h1>
      <StudentManagement />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import StudentManagement from '@/components/StudentManagement.vue'

const { t } = useI18n()
</script>
