<template>
  <main class="section">
    <div class="container stack">
      <h1 id="reservations-title" class="page-title">
        {{ isTeacher ? t('nav.reservations') : t('reservations.title') }}
      </h1>

      <!-- Hasta saber el rol no se sabe qué reservas leer. -->
      <LoadingSpinner v-if="!user" :size="36" />

      <template v-else-if="isTeacher">
        <div role="tablist" aria-labelledby="reservations-title" class="tabs" @keydown="onTabKeydown">
          <button
            v-for="tab in TABS"
            :id="`reservations-tab-${tab}`"
            :key="tab"
            ref="tabButtons"
            type="button"
            role="tab"
            class="tab"
            :aria-selected="activeTab === tab"
            :aria-controls="`reservations-panel-${tab}`"
            :tabindex="activeTab === tab ? 0 : -1"
            @click="selectTab(tab)"
          >
            {{ t(`reservations.tab_${tab}`) }}
          </button>
        </div>

        <!-- Los dos paneles existen (los cita `aria-controls`), pero solo el
             activo monta su lista y lee sus datos. -->
        <div
          v-for="tab in TABS"
          :id="`reservations-panel-${tab}`"
          :key="tab"
          role="tabpanel"
          :aria-labelledby="`reservations-tab-${tab}`"
          :hidden="activeTab !== tab"
        >
          <template v-if="activeTab === tab">
            <TeacherReservationsManagement v-if="tab === 'center'" />
            <MyReservationsList v-else />
          </template>
        </div>
      </template>

      <MyReservationsList v-else />
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { useAuth } from '@/composables/useAuth'
import LoadingSpinner from '@/components/LoadingSpinner.vue'
import MyReservationsList from '@/components/MyReservationsList.vue'
import TeacherReservationsManagement from '@/components/TeacherReservationsManagement.vue'

/**
 * Reservas. El alumnado ve las suyas; el profesorado, dos pestañas: «Del
 * centro» (por defecto) y «Mías» (`?tab=mine`). La pestaña va en la URL para
 * que «Volver» y los enlaces abran la misma.
 */
const TABS = ['center', 'mine'] as const
type Tab = (typeof TABS)[number]

const { t } = useI18n()
const { user, isTeacher } = useAuth()
const route = useRoute()
const router = useRouter()

const activeTab = computed<Tab>(() => (route.query.tab === 'mine' ? 'mine' : 'center'))
const tabButtons = ref<HTMLButtonElement[]>([])

function selectTab(tab: Tab): Promise<unknown> {
  if (tab === activeTab.value) return Promise.resolve()
  // `replace`: cambiar de pestaña no añade un paso al historial.
  return router.replace({ query: { ...route.query, tab: tab === 'center' ? undefined : tab } })
}

/** Flechas, Inicio y Fin mueven el foco y activan la pestaña (patrón WAI-ARIA). */
async function onTabKeydown(event: KeyboardEvent): Promise<void> {
  const current = TABS.indexOf(activeTab.value)
  const target: Record<string, number> = {
    ArrowRight: (current + 1) % TABS.length,
    ArrowLeft: (current - 1 + TABS.length) % TABS.length,
    Home: 0,
    End: TABS.length - 1,
  }
  const next = target[event.key]
  if (next === undefined) return
  event.preventDefault()
  await selectTab(TABS[next])
  await nextTick()
  tabButtons.value.find((button) => button.id === `reservations-tab-${TABS[next]}`)?.focus()
}
</script>
