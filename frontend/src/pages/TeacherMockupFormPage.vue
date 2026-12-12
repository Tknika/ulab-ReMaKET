<template>
  <main class="section">
    <div class="container stack">
      <div class="flex items-center gap-4 flex-wrap">
        <button class="button-secondary text-sm" @click="goBack">
          ← {{ t('teacher_mockups.back') }}
        </button>
        <div class="stack" style="gap: 0.15rem">
          <h1 class="page-title" style="margin: 0">
            {{ isEdit ? t('teacher_mockups.edit_title') : t('teacher_mockups.create_title') }}
          </h1>
          <p class="text-sm" style="color: var(--muted)">
            {{ isEdit ? t('teacher_mockups.edit_hint') : t('teacher_mockups.create_hint') }}
          </p>
        </div>
      </div>

      <div v-if="error" ref="errorBox" class="alert" role="alert" tabindex="-1">{{ error }}</div>
      <div v-if="success" class="alert-success">{{ success }}</div>

      <LoadingSpinner v-if="fetchLoading" :size="32" />

      <form v-else class="stack" @submit.prevent="handleSave">
        <!-- Mockup translations -->
        <div class="panel stack" style="gap: 0.75rem; padding: 1rem">
          <div class="flex items-center justify-between flex-wrap gap-2">
            <div class="stack" style="gap: 0.15rem">
              <h3 class="font-semibold">{{ t('teacher_mockups.mockup_translations') }}</h3>
              <p class="text-xs" style="color: var(--muted)">{{ t('teacher_mockups.translations_hint') }}</p>
            </div>
            <button type="button" class="button-secondary text-xs px-3 py-1.5" @click="addMockupTranslation">
              + {{ t('teacher_mockups.add_translation') }}
            </button>
          </div>
          <div
            v-for="(tr, ti) in form.translations"
            :key="`mockup-tr-${ti}`"
            class="panel stack"
            style="gap: 0.75rem; padding: 0.75rem; border: 1px solid var(--line)"
          >
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2">
                <span
                  class="text-xs font-bold px-2 py-0.5 rounded-full"
                  style="background: color-mix(in srgb, var(--primary) 15%, transparent); color: var(--primary)"
                >
                  {{ { EU: '🇪🇺 Euskera', ES: '🇪🇸 Castellano', EN: '🇬🇧 English' }[tr.language] ?? tr.language }}
                </span>
                <select v-model="tr.language" class="field text-xs" style="width: auto; min-width: 6rem; padding: 0.2rem 0.4rem">
                  <option value="EU">EU</option>
                  <option value="ES">ES</option>
                  <option value="EN">EN</option>
                </select>
              </div>
              <button type="button" class="btn-icon--danger" @click="removeMockupTranslation(ti)" :disabled="form.translations.length <= 1">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <div class="stack" style="gap: 0.5rem">
              <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_mockups.name') }}</label>
              <input v-model="tr.name" type="text" class="field" required />
            </div>
            <div class="stack" style="gap: 0.5rem">
              <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_mockups.short_description') }}</label>
              <input v-model="tr.short_description" type="text" class="field" required />
            </div>
            <div class="stack" style="gap: 0.5rem">
              <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_mockups.description') }}</label>
              <textarea v-model="tr.description" class="field" rows="4" required />
            </div>
          </div>
        </div>
        <!-- VM settings -->
        <div class="panel stack" style="gap: 1rem; padding: 1.5rem">
          <div class="field-row">
            <label for="mockup-gateway" class="text-sm font-medium" style="color: var(--muted)">{{ t('gateways.mockup_gateway') }}</label>
            <div class="flex items-center gap-3 flex-wrap">
              <select id="mockup-gateway" v-model="gatewayId" class="field" style="max-width: 20rem">
                <option :value="null">{{ t('gateways.no_gateway') }}</option>
                <option v-for="g in assignableGateways" :key="g.id" :value="g.id">{{ g.name }}</option>
              </select>
              <GatewayStatusBadge v-if="selectedGateway" :status="selectedGateway" />
            </div>
            <p class="text-xs" style="color: var(--muted)">{{ gatewayHelp }}</p>
          </div>
          <div class="form-grid">
            <div class="stack" style="grid-column: 1 / -1">
              <TemplateSelect
                :template-id="form.isard_template_id"
                :template-name="form.isard_template_name"
                @select="onTemplateSelect"
              />
            </div>
            <div class="stack" style="gap: 0.5rem; grid-column: 1 / -1">
              <label class="flex items-center gap-2 cursor-pointer text-sm font-medium" style="color: var(--muted)">
                <input v-model="form.is_published" type="checkbox" class="rounded" />
                {{ t('teacher_mockups.is_published') }}
              </label>
            </div>
          </div>
        </div>

        <!-- Red local de la maqueta (la aplica su gateway) -->
        <div class="panel" style="padding: 1.5rem">
          <MockupNetworkEditor v-model="network" :published-subnet="publishedSubnet" :statuses="deviceStatuses" />
        </div>

        <!-- Images -->
        <div class="panel stack" style="gap: 0.75rem; padding: 1rem">
          <div class="flex items-center justify-between">
            <h3 class="font-semibold">{{ t('teacher_mockups.images') }}</h3>
            <button type="button" class="button-secondary text-xs px-3 py-1.5" @click="addImage">
              + {{ t('teacher_mockups.add_image') }}
            </button>
          </div>
          <div
            v-for="(image, index) in form.images"
            :key="`image-${index}`"
            class="panel stack"
            style="gap: 0.75rem; padding: 0.75rem; border: 1px solid var(--line)"
          >
            <div class="flex items-center justify-between">
              <span class="text-xs font-semibold" style="color: var(--muted)">#{{ index + 1 }}</span>
              <button type="button" class="btn-icon--danger" @click="removeImage(index)">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <FileUpload v-model="image.url" type="image" />
            <div class="form-grid">
              <div class="stack" style="gap: 0.5rem">
                <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_mockups.alt_text') }}</label>
                <input v-model="image.alt_text" type="text" class="field" />
              </div>
              <div class="stack" style="gap: 0.5rem">
                <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_mockups.position') }}</label>
                <input v-model.number="image.position" type="number" min="0" class="field" />
              </div>
            </div>
          </div>
        </div>

        <!-- Materials -->
        <ResourceTranslationsEditor
          v-model="form.materials"
          kind="material"
          :title="t('teacher_mockups.materials')"
          :add-label="t('teacher_mockups.add_material')"
          :item-label="t('teacher_mockups.material')"
          :default-language="defaultLang()"
        />

        <!-- Practices -->
        <ResourceTranslationsEditor
          v-model="form.practices"
          kind="document"
          multiline-description
          :title="t('teacher_mockups.practices')"
          :add-label="t('teacher_mockups.add_practice')"
          :item-label="t('teacher_mockups.practice')"
          :default-language="defaultLang()"
        />

        <!-- Examples -->
        <ResourceTranslationsEditor
          v-model="form.examples"
          kind="document"
          multiline-description
          :title="t('teacher_mockups.examples')"
          :add-label="t('teacher_mockups.add_example')"
          :item-label="t('teacher_mockups.example')"
          :default-language="defaultLang()"
        />

        <!-- Teaching resources -->
        <ResourceTranslationsEditor
          v-model="form.teaching_resources"
          kind="document"
          multiline-description
          :title="t('teacher_mockups.teaching_resources')"
          :add-label="t('teacher_mockups.add_teaching_resource')"
          :item-label="t('teacher_mockups.teaching_resource')"
          :default-language="defaultLang()"
        />

        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary" @click="goBack">{{ t('common.cancel') }}</button>
          <button type="submit" class="button-primary" :disabled="formLoading">
            {{ formLoading ? t('common.saving') : t('common.save') }}
          </button>
        </div>
      </form>
    </div>
  </main>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { useLocale } from '@/composables/useLocale'
import { getManagedMockup, createMockup, updateMockup } from '@/api/mockups'
import { listCenterGateways } from '@/api/gateways'
import { queryKeys } from '@/queries/keys'
import type { CenterGateway, IsardTemplate, Language, ManagedMockupDetail } from '@/types'
import LoadingSpinner from '@/components/LoadingSpinner.vue'
import TemplateSelect from '@/components/TemplateSelect.vue'
import GatewayStatusBadge from '@/components/GatewayStatusBadge.vue'
import MockupNetworkEditor from '@/components/MockupNetworkEditor.vue'
import FileUpload from '@/components/FileUpload.vue'
import ResourceTranslationsEditor, {
  type ResourceTranslation,
} from '@/components/ResourceTranslationsEditor.vue'
import { hasIncompleteResources } from '@/utils/resourceValidation'
import { apiErrorMessage } from '@/utils/apiError'
import { nextLanguage } from '@/utils/languages'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const { currentLocale } = useLocale()

const mockupId = computed(() => route.params.mockupId as string | undefined)
const isEdit = computed(() => !!mockupId.value)

const formLoading = ref(false)
const error = ref<string | null>(null)
const success = ref<string | null>(null)

// El error se muestra arriba y el botón de guardar está al final de un formulario
// largo: sin esto, quien guarda no lo ve y parece que no ha pasado nada.
const errorBox = ref<HTMLElement | null>(null)
watch(error, async (message) => {
  if (!message) return
  await nextTick()
  errorBox.value?.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
  errorBox.value?.focus({ preventScroll: true })
})

type MockupTr = { language: Language; name: string; short_description: string; description: string }

const emptyForm = () => ({
  translations: [] as MockupTr[],
  isard_template_id: null as string | null,
  isard_template_name: null as string | null,
  is_published: false,
  images: [] as { url: string; alt_text: string | null; position: number }[],
  materials: [] as { translations: ResourceTranslation[] }[],
  practices: [] as { translations: ResourceTranslation[] }[],
  examples: [] as { translations: ResourceTranslation[] }[],
  teaching_resources: [] as { translations: ResourceTranslation[] }[],
})

const form = ref(emptyForm())
// Gateway que conecta la maqueta con IsardVDI: uno de los del centro que esté
// libre (o el que ya tiene). Se guarda con el resto de la ficha. Su estado se
// actualiza con los avisos del servidor.
const queryClient = useQueryClient()
const { data: gatewaysData } = useQuery({ queryKey: queryKeys.centerGateways, queryFn: listCenterGateways })
const centerGateways = computed<CenterGateway[]>(() => gatewaysData.value ?? [])
const gatewayId = ref<string | null>(null)
const assignableGateways = computed(() =>
  centerGateways.value.filter((g) => !g.mockup_id || g.mockup_id === mockupId.value),
)
const selectedGateway = computed(() => centerGateways.value.find((g) => g.id === gatewayId.value) ?? null)
// Red local: por defecto, la de fábrica de MikroTik.
const defaultNetwork = () => ({
  subnet: '192.168.88.0/24',
  router_ip: '192.168.88.1',
  dhcp_enabled: true,
  dhcp_start: '192.168.88.100',
  dhcp_end: '192.168.88.199',
  devices: [] as { name: string; ip: string }[],
})
const network = ref(defaultNetwork())
// La subred publicada es la del gateway guardado; si se elige otro, se verá al guardar.
const savedGatewayId = ref<string | null>(null)
const savedPublishedSubnet = ref<string | null>(null)
// La ficha guardada: rellena el formulario al abrirlo y, después, solo da el
// estado de los equipos, que se recarga cuando el servidor avisa de un cambio.
// Sin caché al salir (`gcTime: 0`): el formulario se rellena siempre con datos
// recién pedidos.
const { data: saved, error: savedError, isPending } = useQuery({
  queryKey: computed(() => queryKeys.managedMockup(mockupId.value ?? '')),
  queryFn: () => getManagedMockup(mockupId.value!),
  enabled: isEdit,
  gcTime: 0,
})
const fetchLoading = computed(() => isEdit.value && isPending.value && !savedError.value)
const deviceStatuses = computed<Record<string, boolean | null>>(() =>
  Object.fromEntries((saved.value?.network.devices ?? []).map((d) => [d.ip, d.reachable ?? null])),
)
const publishedSubnet = computed(() =>
  gatewayId.value && gatewayId.value === savedGatewayId.value ? savedPublishedSubnet.value : null,
)
const gatewayHelp = computed(() => {
  const g = selectedGateway.value
  if (!g) {
    return assignableGateways.value.length ? t('gateways.mockup_gateway_hint') : t('gateways.no_free_gateways')
  }
  if (g.connection !== 'ONLINE') return t('gateways.teacher_help.offline')
  return g.tunnel === 'UP' ? t('gateways.teacher_help.ok') : t('gateways.teacher_help.tunnel')
})

onMounted(() => {
  if (!isEdit.value) {
    // New mockup: start with one translation in the user's language
    form.value.translations.push({ language: (currentLocale.value.toUpperCase() as Language), name: '', short_description: '', description: '' })
  }
})

watch(savedError, (e) => {
  if (e) error.value = apiErrorMessage(e, t('common.error_generic'))
})

// Solo la primera vez: lo que se está editando no se pisa con cada aviso.
let filled = false
watch(
  saved,
  (detail) => {
    if (!detail || filled) return
    filled = true
    fill(detail)
  },
  { immediate: true },
)

function fill(detail: ManagedMockupDetail) {
  gatewayId.value = detail.gateway?.id ?? null
  savedGatewayId.value = gatewayId.value
  savedPublishedSubnet.value = detail.network.published_subnet ?? null
  network.value = {
    subnet: detail.network.subnet,
    router_ip: detail.network.router_ip,
    dhcp_enabled: detail.network.dhcp_enabled,
    dhcp_start: detail.network.dhcp_start,
    dhcp_end: detail.network.dhcp_end,
    devices: detail.network.devices.map((d) => ({ name: d.name, ip: d.ip })),
  }
  form.value = {
    translations: detail.translations.map((tr) => ({ language: tr.language, name: tr.name, short_description: tr.short_description, description: tr.description })),
    isard_template_id: detail.isard_template_id,
    isard_template_name: detail.isard_template_name,
    is_published: detail.is_published,
    images: detail.images.map((i) => ({ url: i.url, alt_text: i.alt_text, position: i.position })),
    materials: detail.materials.map((m) => ({
      translations: m.translations.map((tr) => ({ language: tr.language, title: tr.title, description: tr.description, type: tr.type, url: tr.url, pdf_url: null })),
    })),
    practices: detail.practices.map((p) => ({
      translations: p.translations.map((tr) => ({ language: tr.language, title: tr.title, description: tr.description, type: null, url: null, pdf_url: tr.pdf_url })),
    })),
    examples: detail.examples.map((e) => ({
      translations: e.translations.map((tr) => ({ language: tr.language, title: tr.title, description: tr.description, type: null, url: null, pdf_url: tr.pdf_url })),
    })),
    teaching_resources: detail.teaching_resources.map((tr) => ({
      translations: tr.translations.map((t) => ({ language: t.language, title: t.title, description: t.description, type: null, url: null, pdf_url: t.pdf_url })),
    })),
  }
}

function goBack() {
  router.push(`/${currentLocale.value}/teacher/mockups`)
}

function defaultLang(): Language { return currentLocale.value.toUpperCase() as Language }

function addMockupTranslation() {
  const used = form.value.translations.map((t) => t.language)
  form.value.translations.push({ language: nextLanguage(used), name: '', short_description: '', description: '' })
}
function removeMockupTranslation(ti: number) { if (form.value.translations.length > 1) form.value.translations.splice(ti, 1) }

function onTemplateSelect(template: IsardTemplate | null) {
  form.value.isard_template_id = template?.id ?? null
  form.value.isard_template_name = template?.name ?? null
}

function addImage() { form.value.images.push({ url: '', alt_text: null, position: form.value.images.length }) }
function removeImage(index: number) { form.value.images.splice(index, 1) }

function buildPayload() {
  return {
    translations: form.value.translations
      .filter((tr) => tr.name.trim())
      .map((tr) => ({ ...tr, name: tr.name.trim(), short_description: tr.short_description.trim(), description: tr.description.trim() })),
    isard_template_id: form.value.isard_template_id?.trim() || null,
    gateway_id: gatewayId.value,
    network: {
      ...network.value,
      subnet: network.value.subnet.trim(),
      router_ip: network.value.router_ip.trim(),
      devices: network.value.devices
        .filter((d) => d.name.trim() || d.ip.trim())
        .map((d) => ({ name: d.name.trim(), ip: d.ip.trim() })),
    },
    is_published: form.value.is_published,
    images: form.value.images
      .filter((i) => i.url.trim().length > 0)
      .map((i, idx) => ({ url: i.url.trim(), alt_text: i.alt_text?.trim() || null, position: Number.isFinite(i.position) ? i.position : idx })),
    materials: form.value.materials
      .map((m) => ({
        translations: m.translations
          .filter((tr) => tr.title.trim() && (tr.url ?? '').trim())
          .map((tr) => ({
            language: tr.language,
            title: tr.title.trim(),
            description: tr.description?.trim() || null,
            type: tr.type ?? 'URL',
            url: (tr.url ?? '').trim(),
          })),
      }))
      .filter((m) => m.translations.length > 0),
    practices: form.value.practices
      .map((p) => ({
        translations: p.translations
          .filter((tr) => tr.title.trim() && (tr.pdf_url ?? '').trim())
          .map((tr) => ({
            language: tr.language,
            title: tr.title.trim(),
            description: tr.description?.trim() ?? '',
            pdf_url: (tr.pdf_url ?? '').trim(),
          })),
      }))
      .filter((p) => p.translations.length > 0),
    examples: form.value.examples
      .map((e) => ({
        translations: e.translations
          .filter((tr) => tr.title.trim() && (tr.pdf_url ?? '').trim())
          .map((tr) => ({
            language: tr.language,
            title: tr.title.trim(),
            description: tr.description?.trim() ?? '',
            pdf_url: (tr.pdf_url ?? '').trim(),
          })),
      }))
      .filter((e) => e.translations.length > 0),
    teaching_resources: form.value.teaching_resources
      .map((r) => ({
        translations: r.translations
          .filter((tr) => tr.title.trim() && (tr.pdf_url ?? '').trim())
          .map((tr) => ({
            language: tr.language,
            title: tr.title.trim(),
            description: tr.description?.trim() ?? '',
            pdf_url: (tr.pdf_url ?? '').trim(),
          })),
      }))
      .filter((r) => r.translations.length > 0),
  }
}

async function handleSave() {
  error.value = null
  if (!form.value.translations.some((tr) => tr.name.trim())) {
    error.value = t('teacher_mockups.name_required')
    return
  }
  if (hasIncompleteResources([
    { items: form.value.materials, isMaterial: true },
    { items: form.value.practices, isMaterial: false },
    { items: form.value.examples, isMaterial: false },
    { items: form.value.teaching_resources, isMaterial: false },
  ])) {
    error.value = t('teacher_mockups.resource_incomplete')
    return
  }
  formLoading.value = true
  try {
    const payload = buildPayload()
    if (isEdit.value) {
      await updateMockup(mockupId.value!, payload)
    } else {
      await createMockup(payload)
    }
    await Promise.all(
      [queryKeys.managedMockups, queryKeys.gateways, ...(isEdit.value ? [queryKeys.mockup(mockupId.value!)] : [])].map(
        (queryKey) => queryClient.invalidateQueries({ queryKey }),
      ),
    )
    goBack()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    formLoading.value = false
  }
}
</script>
