<template>
  <main class="section">
    <div class="container stack">
      <h1 class="page-title">{{ t('admin.title') }}</h1>
      <div class="dashboard-grid">
        <RouterLink :to="`/${locale}/admin/centers`" class="stat-card no-underline hover:shadow-xl transition-all duration-200">
          <span class="eyebrow">{{ t('admin.centers') }}</span>
          <p class="text-sm mt-1" style="color: var(--muted)">{{ t('admin.centers_desc') }}</p>
        </RouterLink>
        <RouterLink :to="`/${locale}/admin/users`" class="stat-card no-underline hover:shadow-xl transition-all duration-200">
          <span class="eyebrow">{{ t('admin.users') }}</span>
          <p class="text-sm mt-1" style="color: var(--muted)">{{ t('admin.users_desc') }}</p>
        </RouterLink>
        <RouterLink :to="`/${locale}/admin/mockups`" class="stat-card no-underline hover:shadow-xl transition-all duration-200">
          <span class="eyebrow">{{ t('admin.mockups') }}</span>
          <p class="text-sm mt-1" style="color: var(--muted)">{{ t('admin.mockups_desc') }}</p>
        </RouterLink>
        <RouterLink :to="`/${locale}/admin/gateways`" class="stat-card no-underline hover:shadow-xl transition-all duration-200">
          <span class="eyebrow">{{ t('admin.gateways') }}</span>
          <p class="text-sm mt-1" style="color: var(--muted)">{{ t('admin.gateways_desc') }}</p>
        </RouterLink>
        <RouterLink :to="`/${locale}/admin/statistics`" class="stat-card no-underline hover:shadow-xl transition-all duration-200">
          <span class="eyebrow">{{ t('admin.statistics') }}</span>
          <p class="text-sm mt-1" style="color: var(--muted)">{{ t('admin.statistics_desc') }}</p>
        </RouterLink>
        <RouterLink :to="`/${locale}/admin/backups`" class="stat-card no-underline hover:shadow-xl transition-all duration-200">
          <span class="eyebrow">{{ t('admin.backups') }}</span>
          <p class="text-sm mt-1" style="color: var(--muted)">{{ t('admin.backups_desc') }}</p>
        </RouterLink>
        <RouterLink :to="`/${locale}/admin/impersonations`" class="stat-card no-underline hover:shadow-xl transition-all duration-200">
          <span class="eyebrow">{{ t('admin.impersonations') }}</span>
          <p class="text-sm mt-1" style="color: var(--muted)">{{ t('admin.impersonations_desc') }}</p>
        </RouterLink>
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { useLocale } from '@/composables/useLocale'

const { t } = useI18n()
const { currentLocale: locale } = useLocale()
</script>
