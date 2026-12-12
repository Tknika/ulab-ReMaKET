<template>
  <div class="stack">
    <div class="flex items-center justify-between">
      <h2 class="font-bold text-xl" style="font-family: var(--font-display)">{{ t('teacher_mockups.title') }}</h2>
      <button class="button-primary text-sm" @click="openCreate">
        + {{ t('teacher_mockups.add') }}
      </button>
    </div>

    <div v-if="error" class="alert">{{ error }}</div>
    <div v-if="success" class="alert-success">{{ success }}</div>

    <LoadingSpinner v-if="loading" :size="32" />

    <div v-else class="card-grid">
      <div
        v-for="mockup in mockups"
        :key="mockup.id"
        class="panel flex flex-col gap-3"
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
        <div v-if="mockup.gateway" class="flex items-center gap-2 flex-wrap text-xs" style="color: var(--muted)">
          {{ t('gateways.label') }}
          <GatewayStatusBadge :status="mockup.gateway" />
          <span v-if="mockup.gateway.devices_total">
            · {{ t('gateways.devices_summary', { up: mockup.gateway.devices_up, total: mockup.gateway.devices_total }) }}
          </span>
        </div>
        <div class="flex gap-2 flex-wrap">
          <button class="button-secondary text-xs px-3 py-1.5" @click="editMockup(mockup.id)">
            {{ t('common.edit') }}
          </button>
          <button class="button-secondary text-xs px-3 py-1.5" @click="manageSlotsFor(mockup.id)">
            {{ t('teacher_mockups.manage_slots') }}
          </button>
          <button class="btn-icon--danger" @click="handleDelete(mockup.id)">
            <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
            </svg>
          </button>
        </div>
      </div>

      <div
        v-if="mockups.length === 0"
        class="panel col-span-full text-center"
        style="color: var(--muted)"
      >
        {{ t('teacher_mockups.empty') }}
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { useLocale } from '@/composables/useLocale'
import { listManagedMockups, deleteMockup } from '@/api/mockups'
import { queryKeys } from '@/queries/keys'
import type { ManagedMockupSummary } from '@/types'
import LoadingSpinner from './LoadingSpinner.vue'
import GatewayStatusBadge from './GatewayStatusBadge.vue'
import { pickTranslation } from '@/utils/i18n'
import { apiErrorMessage } from '@/utils/apiError'

const { t } = useI18n()
const router = useRouter()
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

function openCreate() {
  router.push(`/${currentLocale.value}/teacher/mockups/new`)
}

function editMockup(id: string) {
  router.push(`/${currentLocale.value}/teacher/mockups/${id}/edit`)
}

function manageSlotsFor(id: string) {
  router.push(`/${currentLocale.value}/teacher/mockups/${id}/slots`)
}

async function handleDelete(id: string) {
  if (!confirm(t('common.confirm_delete'))) return
  actionError.value = null
  try {
    await deleteMockup(id)
    success.value = t('teacher_mockups.deleted')
    await queryClient.invalidateQueries({ queryKey: queryKeys.managedMockups })
  } catch (e: unknown) {
    actionError.value = apiErrorMessage(e, t('common.error_generic'))
  }
}
</script>
