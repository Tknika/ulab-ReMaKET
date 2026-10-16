<template>
  <div class="panel hover:shadow-xl transition-all duration-200 flex flex-col gap-4">
    <div
      v-if="mockup.image_url"
      class="w-full rounded-xl overflow-hidden"
      style="height: 180px"
    >
      <img
        :src="mockupImageUrl(mockup.image_url)"
        :alt="mockup.image_url ? (pickTranslation(mockup.translations, currentLocale)?.name ?? '') : ''"
        class="w-full h-full object-cover"
      />
    </div>
    <div
      v-else
      class="w-full rounded-xl flex items-center justify-center"
      style="height: 180px; background: var(--line)"
    >
      <svg xmlns="http://www.w3.org/2000/svg" class="h-12 w-12" fill="none" viewBox="0 0 24 24" stroke="currentColor" style="color: var(--muted)">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9.75 9.75l4.5 4.5m0-4.5l-4.5 4.5M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
      </svg>
    </div>

    <div class="flex flex-col gap-2 flex-1">
      <span class="tag">{{ mockup.training_center_name }}</span>
      <h3 class="font-bold text-lg leading-snug" style="font-family: var(--font-display)">
        {{ pickTranslation(mockup.translations, currentLocale)?.name ?? '—' }}
      </h3>
      <p class="text-sm leading-relaxed flex-1" style="color: var(--muted)">
        {{ pickTranslation(mockup.translations, currentLocale)?.short_description ?? '' }}
      </p>
    </div>

    <RouterLink
      :to="`/${currentLocale}/mockups/${mockup.slug}`"
      class="button-secondary text-sm no-underline text-center"
    >
      {{ t('mockups.view_detail') }}
    </RouterLink>
  </div>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { useLocale } from '@/composables/useLocale'
import type { PublicMockupListItem } from '@/types'
import { resolveAppFileUrl } from '@/utils/files'
import { pickTranslation } from '@/utils/i18n'

defineProps<{
  mockup: PublicMockupListItem
}>()

const { t } = useI18n()
const { currentLocale } = useLocale()

function mockupImageUrl(url: string | null) {
  return resolveAppFileUrl(url) ?? undefined
}
</script>
