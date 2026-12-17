<template>
  <section class="stack" aria-labelledby="own-mockups-title">
    <div class="flex items-center justify-between gap-3 flex-wrap">
      <h2 id="own-mockups-title" class="font-bold text-xl" style="font-family: var(--font-display)">
        {{ t('mockups.own_center') }}
      </h2>
      <div class="flex gap-2 flex-wrap">
        <RouterLink :to="`/${currentLocale}/teacher/gateways`" class="button-secondary text-sm no-underline">
          {{ t('gateways.center_title') }}
        </RouterLink>
        <RouterLink
          v-if="mockups.length > 0"
          :to="newMockupPath"
          class="button-primary text-sm no-underline"
          data-test="new-mockup"
        >
          + {{ t('teacher_mockups.add') }}
        </RouterLink>
      </div>
    </div>

    <div v-if="error" class="alert">{{ error }}</div>
    <div v-if="success" class="alert-success">{{ success }}</div>

    <LoadingSpinner v-if="loading" :size="32" />

    <div v-else class="card-grid">
      <article
        v-for="mockup in mockups"
        :key="mockup.id"
        class="panel flex flex-col gap-3"
        data-test="own-mockup"
      >
        <div class="flex items-start justify-between gap-2">
          <h3 class="font-bold leading-snug" style="font-family: var(--font-display)">{{ pickTranslation(mockup.translations, currentLocale)?.name ?? '—' }}</h3>
          <span
            class="text-xs font-semibold px-2 py-1 rounded-lg shrink-0"
            :style="mockup.is_published
              ? 'background: #dcfce7; color: #166534'
              : 'background: #fee2e2; color: #991b1b'"
          >
            {{ mockup.is_published ? t('teacher_mockups.published') : t('teacher_mockups.draft') }}
          </span>
        </div>
        <p class="text-sm flex-1" style="color: var(--muted)">{{ pickTranslation(mockup.translations, currentLocale)?.short_description ?? '' }}</p>
        <div class="flex items-center gap-2 flex-wrap text-xs" style="color: var(--muted)">
          {{ t('gateways.label') }}
          <template v-if="mockup.gateway">
            <GatewayStatusBadge :status="mockup.gateway" />
            <span v-if="mockup.gateway.devices_total">
              · {{ t('gateways.devices_summary', { up: mockup.gateway.devices_up, total: mockup.gateway.devices_total }) }}
            </span>
          </template>
          <span v-else class="text-sm">{{ t('gateways.no_gateway') }}</span>
        </div>
        <div class="flex gap-2 flex-wrap items-center">
          <RouterLink
            :to="`/${currentLocale}/teacher/mockups/${mockup.id}/edit`"
            class="button-secondary text-xs px-3 py-1.5 no-underline"
          >
            {{ t('common.edit') }}
          </RouterLink>
          <RouterLink
            :to="`/${currentLocale}/teacher/mockups/${mockup.id}/slots`"
            class="button-secondary text-xs px-3 py-1.5 no-underline"
          >
            {{ t('teacher_mockups.manage_slots') }}
          </RouterLink>
          <!-- Solo las publicadas tienen ficha en el catálogo. -->
          <RouterLink
            v-if="mockup.is_published"
            :to="`/${currentLocale}/mockups/${mockup.slug}`"
            class="button-secondary text-xs px-3 py-1.5 no-underline"
          >
            {{ t('mockups.view_detail') }}
          </RouterLink>
          <button
            type="button"
            class="btn-icon--danger"
            :aria-label="t('common.delete')"
            :title="t('common.delete')"
            @click="handleDelete(mockup.id)"
          >
            <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
            </svg>
          </button>
        </div>
      </article>

      <div
        v-if="mockups.length === 0"
        class="panel col-span-full flex flex-col items-center gap-3 text-center"
        style="color: var(--muted)"
      >
        <p>{{ t('mockups.own_empty') }}</p>
        <RouterLink :to="newMockupPath" class="button-primary text-sm no-underline" data-test="new-mockup">
          + {{ t('teacher_mockups.add') }}
        </RouterLink>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { useLocale } from '@/composables/useLocale'
import { listManagedMockups, deleteMockup } from '@/api/mockups'
import { queryKeys } from '@/queries/keys'
import type { ManagedMockupSummary } from '@/types'
import LoadingSpinner from './LoadingSpinner.vue'
import GatewayStatusBadge from './GatewayStatusBadge.vue'
import { pickTranslation } from '@/utils/i18n'
import { apiErrorMessage } from '@/utils/apiError'

/**
 * Bloque «De tu centro» de la pantalla de Maquetas (profesorado): todas las
 * maquetas del centro, borradores incluidos, con el estado de su gateway y sus
 * acciones.
 */
const { t } = useI18n()
const { currentLocale } = useLocale()

// El estado del gateway y de los equipos llega con los avisos del servidor.
const queryClient = useQueryClient()
const { data, isPending: loading, error: queryError } = useQuery({
  queryKey: queryKeys.managedMockups,
  queryFn: listManagedMockups,
})
const mockups = computed<ManagedMockupSummary[]>(() => data.value ?? [])
const actionError = ref<string | null>(null)
const error = computed(
  () => actionError.value ?? (queryError.value ? apiErrorMessage(queryError.value, t('common.error_generic')) : null),
)
const success = ref<string | null>(null)
const newMockupPath = computed(() => `/${currentLocale.value}/teacher/mockups/new`)

async function handleDelete(id: string) {
  if (!confirm(t('common.confirm_delete'))) return
  actionError.value = null
  try {
    await deleteMockup(id)
    success.value = t('teacher_mockups.deleted')
    // Si estaba publicada, sale también del catálogo.
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.managedMockups }),
      queryClient.invalidateQueries({ queryKey: queryKeys.mockupCatalog }),
    ])
  } catch (e: unknown) {
    actionError.value = apiErrorMessage(e, t('common.error_generic'))
  }
}
</script>
