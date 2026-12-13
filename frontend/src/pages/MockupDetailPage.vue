<template>
  <main class="section">
    <div class="container">
      <LoadingSpinner v-if="loading" :size="36" />

      <div v-else-if="mockup" class="stack">
        <!-- Hero image -->
        <div
          v-if="mockup.images.length > 0"
          class="w-full rounded-2xl overflow-hidden"
          style="height: 300px"
        >
          <img
            :src="fileUrl(mockup.images[0].url)"
          :alt="mockup.images[0].alt_text ?? (pickMockupTr()?.name ?? '')"
            class="w-full h-full object-cover"
          />
        </div>

        <div class="detail-grid items-start">
          <!-- Left: info -->
          <div class="stack">
            <div>
              <span class="tag">{{ mockup.training_center_name }}</span>
              <h1 class="page-title mt-2">{{ pickMockupTr()?.name }}</h1>
              <p class="lead">{{ pickMockupTr()?.short_description }}</p>
            </div>

            <div class="panel">
              <p class="text-sm leading-relaxed whitespace-pre-line" style="color: var(--muted)">{{ pickMockupTr()?.description }}</p>
            </div>

            <!-- Materials -->
            <div v-if="mockup.materials.length > 0" class="panel stack">
              <h3 class="font-bold" style="font-family: var(--font-display)">{{ t('mockup_detail.materials') }}</h3>
              <div class="stack" style="gap: 0.5rem">
                <template v-for="mat in mockup.materials" :key="mat.id">
                  <a
                    v-if="pickTranslation(mat.translations)"
                    :href="fileUrl(pickTranslation(mat.translations)!.url)"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="chip-link"
                  >
                    <span class="tag text-xs">{{ pickTranslation(mat.translations)!.type }}</span>
                    {{ pickTranslation(mat.translations)!.title }}
                  </a>
                </template>
              </div>
            </div>

            <!-- Practices -->
            <div v-if="mockup.practices.length > 0" class="panel stack">
              <h3 class="font-bold" style="font-family: var(--font-display)">{{ t('mockup_detail.practices') }}</h3>
              <div class="stack" style="gap: 0.5rem">
                <template v-for="prac in mockup.practices" :key="prac.id">
                  <a
                    v-if="pickTranslation(prac.translations)"
                    :href="fileUrl(pickTranslation(prac.translations)!.pdf_url)"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="chip-link"
                  >
                    {{ pickTranslation(prac.translations)!.title }}
                  </a>
                </template>
              </div>
            </div>

            <!-- Teaching resources (teachers only) -->
            <div v-if="isTeacher && teachingResources.length > 0" class="panel stack" style="border: 1px solid var(--brand); background: color-mix(in srgb, var(--brand) 5%, transparent)">
              <div class="flex items-center gap-2">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" style="color: var(--brand)">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
                </svg>
                <h3 class="font-bold" style="font-family: var(--font-display); color: var(--brand)">{{ t('mockup_detail.teaching_resources') }}</h3>
              </div>
              <div class="stack" style="gap: 0.5rem">
                <template v-for="tr in teachingResources" :key="tr.id">
                  <a
                    v-if="pickTranslation(tr.translations)"
                    :href="fileUrl(pickTranslation(tr.translations)!.pdf_url)"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="chip-link"
                  >
                    {{ pickTranslation(tr.translations)!.title }}
                  </a>
                </template>
              </div>
            </div>
          </div>

          <!-- Right: calendar + reservation -->
          <div class="stack">
            <div v-if="error" class="alert">{{ error }}</div>
            <div v-if="reservedOk" class="alert-success">{{ t('mockup_detail.reserved_ok') }}</div>

            <MockupAvailabilityCalendar :slots="visibleSlots">
              <template #slot-action="{ slotItem }">
                <div class="stack" style="gap: 0.35rem; align-items: flex-end">
                  <ReservationButton
                    v-if="canReserve"
                    :slot="slotItem"
                    :mockup-name="pickMockupTr()?.name ?? ''"
                    :already-reserved="reservedSlotIds.has(slotItem.id)"
                    @reserved="onReserved"
                    @error="error = $event"
                  />
                  <span
                    v-if="slotItem.allowed_centers?.length"
                    class="text-xs text-right"
                    style="color: var(--muted); max-width: 14rem"
                  >
                    {{ t('mockup_detail.allowed_centers', { centers: slotItem.allowed_centers.map((c) => c.name).join(', ') }) }}
                  </span>
                </div>
              </template>
            </MockupAvailabilityCalendar>
          </div>
        </div>
      </div>

      <div v-else class="panel text-center" style="color: var(--muted)">
        {{ t('mockups.not_found') }}
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { getPublicMockup, getTeachingResources } from '@/api/mockups'
import { getMyReservations } from '@/api/reservations'
import { queryKeys } from '@/queries/keys'
import { useAuth } from '@/composables/useAuth'
import { useLocale } from '@/composables/useLocale'
import type { PublicMockupDetail, PublicAvailabilitySlot, ReservationListItem, Language } from '@/types'
import LoadingSpinner from '@/components/LoadingSpinner.vue'
import MockupAvailabilityCalendar from '@/components/MockupAvailabilityCalendar.vue'
import ReservationButton from '@/components/ReservationButton.vue'
import { resolveAppFileUrl } from '@/utils/files'

const { t } = useI18n()
const route = useRoute()
const { isAuthenticated, isStudent, isTeacher, user } = useAuth()
const { currentLocale } = useLocale()

// La ficha y su calendario: las plazas libres se actualizan solas cuando
// alguien reserva o el profesorado cambia las franjas.
const slug = computed(() => route.params.slug as string)
const queryClient = useQueryClient()
const { data, isPending: loading } = useQuery({
  queryKey: computed(() => queryKeys.publicMockup(slug.value)),
  queryFn: () => getPublicMockup(slug.value),
})
const mockup = computed<PublicMockupDetail | null>(() => data.value ?? null)
const error = ref<string | null>(null)
const reservedOk = ref(false)

// Los recursos didácticos, solo para el profesorado. Al entrar por la URL o
// recargar, el usuario llega después de montarse la pantalla: `enabled` los
// pide en cuanto se sabe que es profesor. Van por el id de la maqueta para que
// `mockup.changed` (guardar la ficha) los vuelva a pedir.
const { data: teachingResourcesData } = useQuery({
  queryKey: computed(() => queryKeys.teachingResources(mockup.value?.id ?? '')),
  queryFn: () => getTeachingResources(slug.value).catch(() => []),
  enabled: computed(() => isTeacher.value && mockup.value !== null),
})
const teachingResources = computed(() => teachingResourcesData.value ?? [])

// «Ya reservado» sale de las reservas del usuario (las de Mis reservas), no de
// lo hecho en esta visita: sigue ahí al volver y desaparece si se anula.
const canReserve = computed(() => isAuthenticated.value && (isStudent.value || isTeacher.value))
const { data: myReservations } = useQuery({
  queryKey: queryKeys.myReservations,
  queryFn: getMyReservations,
  enabled: canReserve,
})
const reservedSlotIds = computed(
  () => new Set((myReservations.value ?? []).filter((r) => r.status !== 'CANCELLED').map((r) => r.slot.id)),
)

/**
 * Huecos que el usuario puede ver en el calendario.
 *
 * Los huecos restringidos a centros concretos se ocultan a quien no
 * pertenece a ninguno de ellos, para no mostrar como disponible algo que
 * no puede reservar. Los usuarios no autenticados ven todos los huecos.
 */
const visibleSlots = computed<PublicAvailabilitySlot[]>(() => {
  const slots = mockup.value?.availability_slots ?? []
  if (!isAuthenticated.value) return slots
  const centerId = user.value?.training_center_id ?? null
  return slots.filter((slot) => {
    const allowed = slot.allowed_centers ?? []
    if (allowed.length === 0) return true
    return allowed.some((c) => c.id === centerId)
  })
})

/** Return the best available translation: active locale > ES > first */
function pickTranslation<T extends { language: Language }>(translations: T[]): T | null {
  if (!translations.length) return null
  const lang = currentLocale.value.toUpperCase() as Language
  return (
    translations.find((tr) => tr.language === lang) ??
    translations.find((tr) => tr.language === 'ES') ??
    translations[0]
  )
}

/** Shorthand for picking mockup-level translations */
function pickMockupTr() {
  return mockup.value ? pickTranslation(mockup.value.translations) : null
}

async function onReserved(reservation: ReservationListItem) {
  // Al momento, sin esperar a que vuelva la lista.
  queryClient.setQueryData<ReservationListItem[]>(queryKeys.myReservations, (old) => [...(old ?? []), reservation])
  reservedOk.value = true
  error.value = null
  setTimeout(() => { reservedOk.value = false }, 4000)
  // Las plazas ocupadas y Mis reservas, al momento, sin esperar al aviso.
  await Promise.all(
    [queryKeys.publicMockup(slug.value), queryKeys.myReservations].map((queryKey) =>
      queryClient.invalidateQueries({ queryKey }),
    ),
  )
}

function fileUrl(url: string | null) {
  return resolveAppFileUrl(url) ?? undefined
}
</script>
