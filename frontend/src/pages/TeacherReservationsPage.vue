<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('teacher_reservations.title') }}</h1>
      <TeacherReservationsManagement />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import TeacherReservationsManagement from '@/components/TeacherReservationsManagement.vue'

const { t } = useI18n()
</script>
