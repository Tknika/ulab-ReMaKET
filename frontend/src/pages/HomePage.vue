<template>
  <div class="app-shell">
    <SiteHeader />
    <main>
      <!-- Hero -->
      <section class="section" style="background: linear-gradient(135deg, var(--bg) 0%, var(--brand-soft) 100%)">
        <div class="container">
          <div style="display:flex;align-items:center;gap:3rem;flex-wrap:wrap">
            <div class="stack" style="max-width: 36rem;flex:1;min-width:260px">
              <span class="eyebrow">{{ t('brand_tag') }}</span>
              <h1 class="page-title">{{ t('home.hero_title') }}</h1>
              <p class="lead">{{ t('home.hero_subtitle') }}</p>
              <div class="flex gap-4 flex-wrap">
                <RouterLink
                  v-if="isAuthenticated"
                  :to="`/${locale}/dashboard`"
                  class="button-primary no-underline"
                >
                  {{ t('nav.dashboard') }}
                </RouterLink>
                <RouterLink
                  v-else
                  :to="`/${locale}/login`"
                  class="button-primary no-underline"
                >
                  {{ t('nav.login') }}
                </RouterLink>
              </div>
            </div>
            <div style="flex:0 0 auto">
              <img
                src="/images/hero.svg"
                alt="Remaket hero"
                style="width:280px;max-width:100%;opacity:.9"
              />
            </div>
          </div>
        </div>
      </section>

      <!-- Participating centers -->
      <section class="section">
        <div class="container stack">
          <h2 class="font-bold text-2xl" style="font-family: var(--font-display)">
            {{ t('home.centers_title') }}
          </h2>
          <LoadingSpinner v-if="loading" :size="32" />
          <div v-else class="card-grid">
            <div
              v-for="center in centers"
              :key="center.id"
              class="panel flex items-center gap-4"
              style="padding:1.25rem"
            >
              <img
                v-if="center.logo_url"
                :src="centerLogoUrl(center.logo_url)"
                :alt="center.name"
                style="width:56px;height:56px;object-fit:contain;border-radius:8px;background:#fff;padding:4px;border:1px solid var(--line)"
              />
              <div
                v-else
                style="width:56px;height:56px;border-radius:8px;background:var(--line);display:flex;align-items:center;justify-content:center;font-family:var(--font-display);font-weight:700;font-size:1.25rem;color:var(--muted);flex-shrink:0"
              >
                {{ center.name.charAt(0) }}
              </div>
              <div class="stack" style="gap:0.125rem">
                <span class="font-bold" style="font-family:var(--font-display)">{{ center.name }}</span>
                <a
                  v-if="center.website_url"
                  :href="center.website_url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="text-xs no-underline"
                  style="color:var(--brand)"
                >
                  {{ center.website_url }}
                </a>
              </div>
            </div>
            <div v-if="centers.length === 0" class="panel col-span-full text-center" style="color:var(--muted)">
              —
            </div>
          </div>
        </div>
      </section>
    </main>
    <SiteFooter />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useAuth } from '@/composables/useAuth'
import { useLocale } from '@/composables/useLocale'
import { getPublicCenters } from '@/api/trainingCenters'
import type { PublicTrainingCenter } from '@/types'
import SiteHeader from '@/components/SiteHeader.vue'
import SiteFooter from '@/components/SiteFooter.vue'
import LoadingSpinner from '@/components/LoadingSpinner.vue'
import { resolveAppFileUrl } from '@/utils/files'

const { t } = useI18n()
const { isAuthenticated } = useAuth()
const { currentLocale: locale } = useLocale()

const centers = ref<PublicTrainingCenter[]>([])
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    centers.value = await getPublicCenters()
  } finally {
    loading.value = false
  }
})

function centerLogoUrl(url: string | null) {
  return resolveAppFileUrl(url) ?? undefined
}
</script>
