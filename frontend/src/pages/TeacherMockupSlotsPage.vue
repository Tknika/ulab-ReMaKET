<template>
  <main class="section">
    <div class="container stack">
      <div class="flex items-center gap-4 flex-wrap">
        <button class="button-secondary text-sm" type="button" @click="goBack">
          ← {{ t('teacher_mockups.back') }}
        </button>
        <h1 class="page-title">{{ t('teacher_mockups.manage_slots') }}</h1>
        <span v-if="mockup" style="color: var(--muted)">— {{ pickTranslation(mockup.translations, currentLocale)?.name }}</span>
      </div>

      <div v-if="error" class="alert">{{ error }}</div>
      <div v-if="success" class="alert-success">{{ success }}</div>

      <LoadingSpinner v-if="pageLoading" :size="32" />

      <div v-else-if="mockup" class="slots-two-col">
        <!-- LEFT: unified slot form -->
        <div class="panel stack" style="gap: 1rem; padding: 1.25rem">
          <h3 class="font-semibold" style="font-family: var(--font-display)">{{ t('teacher_mockups.add_slot') }}</h3>

          <div class="stack" style="gap: 0.75rem">
            <div class="stack" style="gap: 0.4rem">
              <label class="text-sm font-medium" style="color: var(--muted)">
                {{ repeats ? t('common.from') : t('common.date') }}
              </label>
              <input v-model="form.date" type="date" class="field" />
            </div>

            <div class="stack" style="gap: 0.4rem">
              <label class="text-sm font-medium" style="color: var(--muted)">{{ t('slots.starts_at') }}</label>
              <input v-model="form.start_time" type="time" class="field" />
            </div>

            <div class="stack" style="gap: 0.4rem">
              <label class="text-sm font-medium" style="color: var(--muted)">{{ t('slots.ends_at') }}</label>
              <input v-model="form.end_time" type="time" class="field" />
            </div>

            <div class="stack" style="gap: 0.4rem">
              <label class="text-sm font-medium" style="color: var(--muted)">{{ t('slots.capacity') }}</label>
              <input v-model.number="form.capacity" type="number" min="1" class="field" />
            </div>

            <div class="stack" style="gap: 0.5rem">
              <label class="text-sm font-medium" style="color: var(--muted)">
                {{ t('teacher_mockups.allowed_centers') }}
              </label>
              <p class="text-xs" style="color: var(--muted)">{{ t('teacher_mockups.allowed_centers_hint') }}</p>
              <div v-if="centers.length === 0" class="text-xs" style="color: var(--muted)">
                {{ t('teacher_mockups.no_centers') }}
              </div>
              <div v-else class="flex flex-wrap gap-2">
                <label
                  v-for="center in centers"
                  :key="center.id"
                  class="weekday-chip"
                  :class="{ 'weekday-chip--active': form.allowed_center_ids.includes(center.id) }"
                >
                  <input
                    type="checkbox"
                    class="sr-only"
                    :checked="form.allowed_center_ids.includes(center.id)"
                    @change="toggleAllowedCenter(center.id)"
                  />
                  {{ center.name }}
                </label>
              </div>
            </div>

            <button
              type="button"
              class="repeat-toggle"
              :class="{ 'repeat-toggle--active': repeats }"
              @click="repeats = !repeats"
            >
              <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
              </svg>
              {{ t('teacher_mockups.repeats') }}
            </button>

            <template v-if="repeats">
              <div class="stack" style="gap: 0.4rem">
                <label class="text-sm font-medium" style="color: var(--muted)">{{ t('common.to') }}</label>
                <input v-model="form.end_date" type="date" class="field" />
              </div>

              <div class="stack" style="gap: 0.5rem">
                <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_mockups.repeat_weekdays') }}</label>
                <div class="flex flex-wrap gap-2">
                  <label
                    v-for="wd in weekdayOptions"
                    :key="wd.value"
                    class="weekday-chip"
                    :class="{ 'weekday-chip--active': form.weekdays.includes(wd.value) }"
                  >
                    <input
                      type="checkbox"
                      class="sr-only"
                      :checked="form.weekdays.includes(wd.value)"
                      @change="toggleWeekday(wd.value)"
                    />
                    {{ wd.label }}
                  </label>
                </div>
              </div>
            </template>
          </div>

          <button
            type="button"
            class="button-primary w-full"
            :disabled="slotActionLoading"
            @click="handleSave"
          >
            {{ slotActionLoading ? t('common.saving') : t('teacher_mockups.add_slot') }}
          </button>
        </div>

        <!-- RIGHT: calendar + bulk cancel -->
        <div class="stack" style="gap: 1rem">
          <div class="panel stack" style="gap: 0.75rem; padding: 1.25rem">
            <TeacherSlotsCalendar
              :slots="mockup.availability_slots"
              :disabled="slotActionLoading"
              @cancel-slot="openCancelModal"
            />
          </div>

          <!-- Bulk cancel panel -->
          <div class="panel stack" style="gap: 1rem; padding: 1.25rem">
            <div class="flex items-center justify-between">
              <h3 class="font-semibold" style="font-family: var(--font-display)">{{ t('teacher_mockups.bulk_cancel_title') }}</h3>
              <button
                type="button"
                class="button-danger text-xs px-3 py-1.5"
                :disabled="slotActionLoading || bulkAffectedSlots.length === 0 || !bulkForm.reason.trim()"
                @click="confirmBulkCancel"
              >
                {{ slotActionLoading ? t('common.saving') : t('teacher_mockups.bulk_cancel_confirm') }}
              </button>
            </div>
            <div class="form-grid">
              <div class="stack" style="gap: 0.4rem">
                <label class="text-sm font-medium" style="color: var(--muted)">{{ t('common.from') }}</label>
                <input v-model="bulkForm.start_date" type="date" class="field" />
              </div>
              <div class="stack" style="gap: 0.4rem">
                <label class="text-sm font-medium" style="color: var(--muted)">{{ t('common.to') }}</label>
                <input v-model="bulkForm.end_date" type="date" class="field" />
              </div>
            </div>
            <div class="stack" style="gap: 0.4rem">
              <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_mockups.repeat_weekdays') }}</label>
              <div class="flex flex-wrap gap-2">
                <label
                  v-for="wd in weekdayOptions"
                  :key="wd.value"
                  class="weekday-chip"
                  :class="{ 'weekday-chip--active': bulkForm.weekdays.includes(wd.value) }"
                >
                  <input type="checkbox" class="sr-only" :checked="bulkForm.weekdays.includes(wd.value)" @change="toggleBulkWeekday(wd.value)" />
                  {{ wd.label }}
                </label>
              </div>
            </div>
            <div class="stack" style="gap: 0.4rem">
              <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_reservations.reason') }}</label>
              <textarea v-model="bulkForm.reason" class="field" rows="2" />
            </div>
            <p class="text-sm" style="color: var(--muted)">
              {{ t('teacher_mockups.bulk_affected', { count: bulkAffectedSlots.length }) }}
            </p>
          </div>
        </div>
      </div>

      <!-- Cancel reason modal -->
      <ModalShell
        v-if="cancelTargetId"
        :title="t('teacher_mockups.confirm_cancel_slot')"
        max-width="32rem"
        @close="cancelTargetId = null"
      >
        <form class="stack" @submit.prevent="confirmCancelSlot">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">
              {{ t('teacher_reservations.reason') }}
            </label>
            <textarea v-model="cancelReason" class="field" rows="3" required />
          </div>
          <div class="flex gap-3 justify-end">
            <button type="button" class="button-secondary text-sm" @click="cancelTargetId = null">
              {{ t('common.cancel') }}
            </button>
            <button type="submit" class="button-danger text-sm" :disabled="slotActionLoading">
              {{ slotActionLoading ? t('common.saving') : t('slots.cancel') }}
            </button>
          </div>
        </form>
      </ModalShell>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { queryKeys } from '@/queries/keys'
import { useLocale } from '@/composables/useLocale'
import { getManagedMockup, createSlot, batchCreateSlots, cancelSlot, bulkCancelSlots } from '@/api/mockups'
import { getPublicCenters } from '@/api/trainingCenters'
import type { ManagedMockupDetail, PublicTrainingCenter } from '@/types'
import LoadingSpinner from '@/components/LoadingSpinner.vue'
import ModalShell from '@/components/ModalShell.vue'
import TeacherSlotsCalendar from '@/components/TeacherSlotsCalendar.vue'
import { pickTranslation } from '@/utils/i18n'
import { buildMadridIsoDateTime, toMadridDateStr } from '@/utils/datetime'
import { apiErrorMessage } from '@/utils/apiError'

const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const { currentLocale } = useLocale()

const mockupId = route.params.mockupId as string

// Las franjas y sus reservas se actualizan con los avisos del servidor (otra
// persona del centro crea o anula franjas, el alumnado reserva…).
const queryClient = useQueryClient()
const { data, isPending: pageLoading, error: loadError } = useQuery({
  queryKey: queryKeys.managedMockup(mockupId),
  queryFn: () => getManagedMockup(mockupId),
})
const mockup = computed<ManagedMockupDetail | null>(() => (data.value ? normalizeMockup(data.value) : null))
const centers = ref<PublicTrainingCenter[]>([])
const slotActionLoading = ref(false)
const error = ref<string | null>(null)
const success = ref<string | null>(null)
const cancelTargetId = ref<string | null>(null)
const cancelReason = ref('')
const repeats = ref(false)

const bulkForm = ref({ start_date: '', end_date: '', weekdays: [0, 1, 2, 3, 4] as number[], reason: '' })

const bulkAffectedSlots = computed(() => {
  if (!mockup.value) return []
  const { start_date, end_date, weekdays } = bulkForm.value
  if (!start_date || !end_date || weekdays.length === 0) return []
  // Comparamos fechas en timezone de Madrid para evitar desfases por DST
  return mockup.value.availability_slots.filter((s) => {
    if (s.is_cancelled) return false
    const madridDate = toMadridDateStr(s.starts_at)
    if (madridDate < start_date || madridDate > end_date) return false
    const d = new Date(s.starts_at)
    // Calcular día de semana en Madrid (0=lunes...6=domingo)
    const madridDayOfWeek = new Date(
      d.toLocaleString('en-US', { timeZone: 'Europe/Madrid' }),
    ).getDay()
    const wd = (madridDayOfWeek + 6) % 7
    return weekdays.includes(wd)
  })
})

function toggleBulkWeekday(day: number) {
  const days = bulkForm.value.weekdays
  bulkForm.value.weekdays = days.includes(day)
    ? days.filter((d) => d !== day)
    : [...days, day].sort((a, b) => a - b)
}

async function confirmBulkCancel() {
  if (!mockup.value || bulkAffectedSlots.value.length === 0 || !bulkForm.value.reason.trim()) return
  slotActionLoading.value = true
  error.value = null
  try {
    await bulkCancelSlots(mockup.value.id, {
      slot_ids: bulkAffectedSlots.value.map((s) => s.id),
      reason: bulkForm.value.reason.trim(),
    })
    bulkForm.value = { start_date: '', end_date: '', weekdays: [0, 1, 2, 3, 4], reason: '' }
    success.value = t('teacher_mockups.bulk_slots_cancelled')
    await refreshMockup()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    slotActionLoading.value = false
  }
}

const form = ref({
  date: '',
  end_date: '',
  start_time: '09:00',
  end_time: '10:00',
  capacity: 1,
  weekdays: [0, 1, 2, 3, 4] as number[],
  allowed_center_ids: [] as string[],
})

const weekdayOptions = computed(() => {
  const base = new Date(2024, 0, 1)
  return Array.from({ length: 7 }, (_, index) => {
    const day = new Date(base)
    day.setDate(base.getDate() + index)
    return { value: index, label: day.toLocaleDateString(locale.value, { weekday: 'short' }) }
  })
})

function goBack() {
  router.push(`/${currentLocale.value}/teacher/mockups`)
}

function normalizeMockup(detail: ManagedMockupDetail): ManagedMockupDetail {
  return {
    ...detail,
    availability_slots: [...detail.availability_slots].sort((a, b) => a.starts_at.localeCompare(b.starts_at)),
  }
}

function resetForm() {
  form.value = { date: '', end_date: '', start_time: '09:00', end_time: '10:00', capacity: 1, weekdays: [0, 1, 2, 3, 4], allowed_center_ids: [] }
  repeats.value = false
}

function toggleAllowedCenter(centerId: string) {
  const ids = form.value.allowed_center_ids
  form.value.allowed_center_ids = ids.includes(centerId)
    ? ids.filter((id) => id !== centerId)
    : [...ids, centerId]
}

watch(loadError, (e) => {
  if (e) error.value = apiErrorMessage(e, t('common.error_generic'))
})

onMounted(async () => {
  centers.value = await getPublicCenters().catch(() => [] as PublicTrainingCenter[])
})

function refreshMockup(): Promise<void> {
  // La ficha pública (calendario del alumnado) se actualiza con el aviso.
  return queryClient.invalidateQueries({ queryKey: queryKeys.mockup(mockupId) })
}

function toggleWeekday(day: number) {
  const days = form.value.weekdays
  form.value.weekdays = days.includes(day)
    ? days.filter((d) => d !== day)
    : [...days, day].sort((a, b) => a - b)
}

function buildIsoDateTime(date: string, time: string) {
  return buildMadridIsoDateTime(date, time)
}

async function handleSave() {
  if (!mockup.value) return
  const { date, end_date, start_time, end_time, capacity, weekdays } = form.value

  if (!date || !start_time || !end_time || end_time <= start_time) {
    error.value = t('teacher_mockups.slot_form_invalid')
    return
  }
  if (repeats.value && (!end_date || end_date < date || weekdays.length === 0)) {
    error.value = t('teacher_mockups.batch_form_invalid')
    return
  }

  slotActionLoading.value = true
  error.value = null
  try {
    if (repeats.value) {
      await batchCreateSlots(mockup.value.id, {
        start_date: date,
        end_date,
        weekdays,
        ranges: [{ start_time, end_time }],
        capacity: Math.max(1, Number(capacity) || 1),
        allowed_center_ids: form.value.allowed_center_ids,
      })
      success.value = t('teacher_mockups.batch_slots_created')
    } else {
      await createSlot(mockup.value.id, {
        starts_at: buildIsoDateTime(date, start_time),
        ends_at: buildIsoDateTime(date, end_time),
        capacity: Math.max(1, Number(capacity) || 1),
        allowed_center_ids: form.value.allowed_center_ids,
      })
      success.value = t('teacher_mockups.slot_created')
    }
    resetForm()
    await refreshMockup()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    slotActionLoading.value = false
  }
}

function openCancelModal(slotId: string) {
  cancelTargetId.value = slotId
  cancelReason.value = ''
}

async function confirmCancelSlot() {
  if (!mockup.value || !cancelTargetId.value) return
  slotActionLoading.value = true
  error.value = null
  try {
    await cancelSlot(mockup.value.id, cancelTargetId.value, {
      reason: cancelReason.value.trim() || t('teacher_mockups.cancel_reason_default'),
    })
    cancelTargetId.value = null
    success.value = t('teacher_mockups.slot_cancelled')
    await refreshMockup()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    slotActionLoading.value = false
  }
}
</script>
