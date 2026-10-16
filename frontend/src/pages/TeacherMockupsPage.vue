<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('teacher_mockups.title') }}</h1>
      <TeacherMockupManagement />
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import TeacherMockupManagement from '@/components/TeacherMockupManagement.vue'

const { t } = useI18n()
</script>
