<template>
  <main class="section">
    <div class="container stack">
      <div>
        <span class="eyebrow">{{ t('brand_tag') }}</span>
        <h1 class="page-title">{{ t('mockups.title') }}</h1>
      </div>

      <!-- Profesorado: lo de su centro primero y, debajo, las de los demás. -->
      <template v-if="isTeacher">
        <TeacherMockupManagement />
        <section class="stack" aria-labelledby="other-mockups-title">
          <h2 id="other-mockups-title" class="font-bold text-xl" style="font-family: var(--font-display)">
            {{ t('mockups.other_centers') }}
          </h2>
          <LoadingSpinner v-if="loading" :size="36" />
          <div v-else-if="error" class="alert">{{ error }}</div>
          <div v-else-if="catalog.length > 0" class="card-grid" data-test="catalog">
            <MockupCard v-for="m in catalog" :key="m.slug" :mockup="m" />
          </div>
          <div v-else class="panel text-center" style="color: var(--muted)">
            {{ t('mockups.others_empty') }}
          </div>
        </section>
      </template>

      <!-- Alumnado y administración: el catálogo completo, sin bloques. -->
      <template v-else>
        <LoadingSpinner v-if="loading" :size="36" />
        <div v-else-if="error" class="alert">{{ error }}</div>
        <div v-else-if="catalog.length > 0" class="card-grid" data-test="catalog">
          <MockupCard v-for="m in catalog" :key="m.slug" :mockup="m" />
        </div>
        <div v-else class="panel text-center" style="color: var(--muted)">
          {{ t('mockups.empty') }}
        </div>
      </template>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery } from '@tanstack/vue-query'
import { getPublicMockups, listManagedMockups } from '@/api/mockups'
import { useAuth } from '@/composables/useAuth'
import { queryKeys } from '@/queries/keys'
import type { PublicMockupListItem } from '@/types'
import MockupCard from '@/components/MockupCard.vue'
import LoadingSpinner from '@/components/LoadingSpinner.vue'
import TeacherMockupManagement from '@/components/TeacherMockupManagement.vue'
import { apiErrorMessage } from '@/utils/apiError'

const { t } = useI18n()
const { isTeacher } = useAuth()

const catalogQuery = useQuery({
  queryKey: queryKeys.mockupCatalog,
  queryFn: getPublicMockups,
})
// Las del centro (las mismas que lee el bloque «De tu centro»: una sola petición).
const managedQuery = useQuery({
  queryKey: queryKeys.managedMockups,
  queryFn: listManagedMockups,
  enabled: isTeacher,
})

const loading = computed(
  () => catalogQuery.isPending.value || (isTeacher.value && managedQuery.isPending.value),
)
const error = computed(() =>
  catalogQuery.error.value ? apiErrorMessage(catalogQuery.error.value, t('common.error_generic')) : null,
)

/** El catálogo; para el profesorado, sin las de su centro, que ya salen arriba. */
const catalog = computed<PublicMockupListItem[]>(() => {
  const all = catalogQuery.data.value ?? []
  if (!isTeacher.value) return all
  const own = new Set((managedQuery.data.value ?? []).map((m) => m.id))
  return all.filter((m) => !own.has(m.id))
})
</script>
