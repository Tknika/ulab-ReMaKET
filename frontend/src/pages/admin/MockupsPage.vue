<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('admin.mockups') }}</h1>
      <LoadingSpinner v-if="loading" :size="36" />
      <div v-else class="panel" style="padding: 0; overflow: hidden">
        <table class="data-table">
          <thead>
            <tr>
              <th>{{ t('teacher_mockups.name') }}</th>
              <th>{{ t('statistics.center') }}</th>
              <th>{{ t('admin.teacher') }}</th>
              <th>{{ t('teacher_mockups.published') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in mockups" :key="m.id">
              <td>{{ m.name }}</td>
              <td>{{ m.training_center_name }}</td>
              <td>{{ m.teacher_name }}</td>
              <td>
                <span
                  class="text-xs font-semibold px-2 py-1 rounded-lg"
                  :style="m.is_published ? 'background: #dcfce7; color: #166534' : 'background: #fee2e2; color: #991b1b'"
                >
                  {{ m.is_published ? t('teacher_mockups.published') : t('teacher_mockups.draft') }}
                </span>
              </td>
            </tr>
            <tr v-if="mockups.length === 0">
              <td colspan="4" class="text-center py-8" style="color: var(--muted)">{{ t('mockups.empty') }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { adminListMockups } from '@/api/mockups'
import type { AdminMockupSummary } from '@/types'
import LoadingSpinner from '@/components/LoadingSpinner.vue'

const { t } = useI18n()
const mockups = ref<AdminMockupSummary[]>([])
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try { mockups.value = await adminListMockups() }
  finally { loading.value = false }
})
</script>
