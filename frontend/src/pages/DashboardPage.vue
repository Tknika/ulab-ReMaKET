<template>
  <main class="section">
    <div class="container stack">
      <div>
        <span class="eyebrow">{{ t('nav.dashboard') }}</span>
        <h1 class="page-title">{{ t('dashboard.title') }}, {{ user?.first_name }}</h1>
      </div>

      <div class="dashboard-grid">
        <RouterLink
          v-for="card in dashboardCards"
          :key="card.to"
          :to="card.to"
          class="stat-card no-underline hover:shadow-xl transition-all duration-200"
        >
          <span class="eyebrow">{{ t(card.title) }}</span>
          <p class="text-sm mt-1" style="color: var(--muted)">{{ t(card.description) }}</p>
        </RouterLink>
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { useAuth } from '@/composables/useAuth'
import { useNavigation } from '@/composables/useNavigation'

const { t } = useI18n()
const { user } = useAuth()
const { dashboardCards } = useNavigation()
</script>
