<template>
  <main class="section">
    <div class="container stack">
      <div>
        <span class="eyebrow">{{ t('brand_tag') }}</span>
        <h1 class="page-title">{{ t('mockups.title') }}</h1>
      </div>

      <LoadingSpinner v-if="loading" :size="36" />

      <div v-else-if="mockups.length > 0" class="card-grid">
        <MockupCard v-for="m in mockups" :key="m.slug" :mockup="m" />
      </div>

      <div v-else class="panel text-center" style="color: var(--muted)">
        {{ t('mockups.empty') }}
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { getPublicMockups } from '@/api/mockups'
import type { PublicMockupListItem } from '@/types'
import MockupCard from '@/components/MockupCard.vue'
import LoadingSpinner from '@/components/LoadingSpinner.vue'

const { t } = useI18n()
const mockups = ref<PublicMockupListItem[]>([])
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    mockups.value = await getPublicMockups()
  } finally {
    loading.value = false
  }
})
</script>
