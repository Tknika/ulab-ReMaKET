<template>
  <div class="stack">
    <div class="flex items-center justify-between">
      <h2 class="font-bold text-xl" style="font-family: var(--font-display)">{{ t('statistics.title') }}</h2>
    </div>

    <LoadingSpinner v-if="loading" :size="32" />

    <div v-else-if="stats" class="stack">
      <div class="dashboard-grid">
        <div class="stat-card">
          <span class="eyebrow">{{ t('statistics.total_mockups') }}</span>
          <span class="text-3xl font-bold" style="font-family: var(--font-display)">{{ stats.total_mockups }}</span>
        </div>
        <div class="stat-card">
          <span class="eyebrow">{{ t('statistics.total_reservations') }}</span>
          <span class="text-3xl font-bold" style="font-family: var(--font-display)">{{ stats.total_reservations }}</span>
        </div>
        <div class="stat-card">
          <span class="eyebrow">{{ t('statistics.total_slots') }}</span>
          <span class="text-3xl font-bold" style="font-family: var(--font-display)">{{ stats.total_slots }}</span>
        </div>
      </div>

      <div class="panel stack">
        <h3 class="font-bold" style="font-family: var(--font-display)">{{ t('statistics.by_mockup') }}</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>{{ t('statistics.mockup_name') }}</th>
              <th>{{ t('statistics.center') }}</th>
              <th>{{ t('statistics.reservations') }}</th>
              <th>{{ t('statistics.slots') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in stats.reservations_by_mockup" :key="row.mockup_id">
              <td>{{ row.mockup_name }}</td>
              <td>{{ row.training_center_name }}</td>
              <td>{{ row.reservation_count }}</td>
              <td>{{ row.slot_count }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { adminGetStatistics } from '@/api/mockups'
import type { AdminStatistics } from '@/types'
import LoadingSpinner from './LoadingSpinner.vue'

const { t } = useI18n()
const stats = ref<AdminStatistics | null>(null)
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    stats.value = await adminGetStatistics()
  } finally {
    loading.value = false
  }
})
</script>
