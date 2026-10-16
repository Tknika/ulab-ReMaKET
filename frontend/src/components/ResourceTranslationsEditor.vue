<template>
  <div class="panel stack" style="gap: 0.75rem; padding: 1rem">
    <div class="flex items-center justify-between flex-wrap gap-2">
      <div class="stack" style="gap: 0.15rem">
        <h3 class="font-semibold">{{ title }}</h3>
        <p class="text-xs" style="color: var(--muted)">
          {{ t('teacher_mockups.resource_translations_hint') }}
        </p>
      </div>
      <button type="button" class="button-secondary text-xs px-3 py-1.5" @click="addItem">
        + {{ addLabel }}
      </button>
    </div>

    <div
      v-for="(item, index) in model"
      :key="`${kind}-${index}`"
      class="panel stack"
      :class="{ 'resource-incomplete': itemIncomplete(item) }"
      style="gap: 0.75rem; padding: 0.75rem; border: 1px solid var(--line)"
    >
      <div class="flex items-center justify-between gap-2">
        <div class="flex items-center gap-2 flex-wrap">
          <span class="text-sm font-semibold">
            {{ resourceTitle(item.translations) || `${itemLabel} #${index + 1}` }}
          </span>
          <span
            v-for="tr in item.translations"
            :key="tr.language"
            class="text-xs px-1.5 py-0.5 rounded font-bold"
            style="background: color-mix(in srgb, var(--primary) 12%, transparent); color: var(--primary)"
          >{{ tr.language }}</span>
          <span
            v-if="itemIncomplete(item)"
            class="text-xs font-medium px-1.5 py-0.5 rounded"
            style="background: #fee2e2; color: #991b1b"
          >{{ t('teacher_mockups.resource_incomplete_field') }}</span>
        </div>
        <button type="button" class="btn-icon--danger" @click="removeItem(index)">
          <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <div
        v-for="(tr, ti) in item.translations"
        :key="`${kind}-tr-${ti}`"
        class="panel stack"
        style="gap: 0.5rem; padding: 0.6rem; background: color-mix(in srgb, var(--surface) 60%, transparent)"
      >
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <span
              class="text-xs font-bold px-2 py-0.5 rounded-full"
              style="background: color-mix(in srgb, var(--primary) 15%, transparent); color: var(--primary)"
            >{{ languageLabel(tr.language) }}</span>
            <select
              v-model="tr.language"
              class="field text-xs"
              style="width: auto; min-width: 5rem; padding: 0.2rem 0.4rem"
            >
              <option v-for="lang in LANGUAGES" :key="lang" :value="lang">{{ lang }}</option>
            </select>
          </div>
          <button type="button" class="btn-icon--danger" @click="removeTranslation(index, ti)">
            <svg xmlns="http://www.w3.org/2000/svg" class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div class="form-grid">
          <div class="stack" style="gap: 0.5rem; grid-column: 1 / -1">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('common.name') }}</label>
            <input
              v-model="tr.title"
              type="text"
              class="field"
              :class="{ 'field--error': titleMissing(tr) }"
            />
            <span v-if="titleMissing(tr)" class="field-error-text">{{ t('teacher_mockups.resource_incomplete_field') }}</span>
          </div>
          <div class="stack" style="gap: 0.5rem; grid-column: 1 / -1">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('common.description') }}</label>
            <textarea v-if="multilineDescription" v-model="tr.description" class="field" rows="2" />
            <input v-else v-model="tr.description" type="text" class="field" />
          </div>

          <!-- Material: selector de tipo + URL/PDF -->
          <template v-if="isMaterial">
            <div class="stack" style="gap: 0.5rem">
              <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_mockups.type') }}</label>
              <select v-model="tr.type" class="field">
                <option value="PDF">{{ t('teacher_mockups.material_type_pdf') }}</option>
                <option value="URL">{{ t('teacher_mockups.material_type_url') }}</option>
                <option value="VIDEO">{{ t('teacher_mockups.material_type_video') }}</option>
              </select>
            </div>
            <div class="stack" style="gap: 0.5rem; grid-column: 1 / -1">
              <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_mockups.url') }}</label>
              <div
                :class="{ 'field--error': fileMissing(tr) }"
                style="border-radius: 0.75rem; border: 1.5px solid transparent"
              >
                <FileUpload v-if="tr.type === 'PDF'" v-model="tr.url" type="pdf" />
                <input v-else v-model="tr.url" type="url" class="field" :class="{ 'field--error': fileMissing(tr) }" />
              </div>
              <span v-if="fileMissing(tr)" class="field-error-text">{{ t('teacher_mockups.resource_incomplete_field') }}</span>
            </div>
          </template>

          <!-- Documentos (prácticas, ejemplos, recursos): PDF -->
          <div v-else class="stack" style="gap: 0.5rem; grid-column: 1 / -1">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('teacher_mockups.url') }}</label>
            <div
              :class="{ 'field--error': fileMissing(tr) }"
              style="border-radius: 0.75rem; border: 1.5px solid transparent"
            >
              <FileUpload v-model="tr.pdf_url" type="pdf" />
            </div>
            <span v-if="fileMissing(tr)" class="field-error-text">{{ t('teacher_mockups.resource_incomplete_field') }}</span>
          </div>
        </div>
      </div>

      <button type="button" class="button-secondary text-xs" @click="addTranslation(index)">
        + {{ t('teacher_mockups.add_language_version') }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import FileUpload from '@/components/FileUpload.vue'
import { LANGUAGES, languageLabel, nextLanguage } from '@/utils/languages'
import { isIncompleteTranslation, resourceFile } from '@/utils/resourceValidation'
import type { Language, MaterialType } from '@/types'

/** Traducción de un recurso (material o documento). */
export interface ResourceTranslation {
  language: Language
  title: string
  description: string | null
  /** Solo para materiales. */
  type: MaterialType | null
  /** Solo para materiales. */
  url: string | null
  /** Solo para documentos (prácticas, ejemplos, recursos). */
  pdf_url: string | null
}

export interface ResourceItem {
  translations: ResourceTranslation[]
}

const props = withDefaults(
  defineProps<{
    /** Identificador del tipo de recurso: 'material' usa type+url, el resto pdf_url. */
    kind: 'material' | 'document'
    title: string
    addLabel: string
    itemLabel: string
    /** Idioma por defecto al crear una traducción. */
    defaultLanguage: Language
    /** Usa textarea en la descripción (prácticas/ejemplos/recursos). */
    multilineDescription?: boolean
  }>(),
  { multilineDescription: false },
)

const model = defineModel<ResourceItem[]>({ required: true })

const isMaterial = computed(() => props.kind === 'material')

const { t } = useI18n()

function emptyTranslation(): ResourceTranslation {
  return props.kind === 'material'
    ? { language: props.defaultLanguage, title: '', description: null, type: 'URL', url: '', pdf_url: null }
    : { language: props.defaultLanguage, title: '', description: '', type: null, url: null, pdf_url: '' }
}

function addItem(): void {
  model.value = [...model.value, { translations: [emptyTranslation()] }]
}

function removeItem(index: number): void {
  model.value = model.value.filter((_, i) => i !== index)
}

function addTranslation(index: number): void {
  const used = model.value[index].translations.map((tr) => tr.language)
  model.value = model.value.map((item, i) =>
    i === index
      ? {
          ...item,
          translations: [
            ...item.translations,
            { ...emptyTranslation(), language: nextLanguage(used) },
          ],
        }
      : item,
  )
}

function removeTranslation(index: number, ti: number): void {
  model.value = model.value.map((item, i) =>
    i === index
      ? { ...item, translations: item.translations.filter((_, j) => j !== ti) }
      : item,
  )
}

/** Primer título no vacío entre las traducciones del recurso. */
function resourceTitle(translations: ResourceTranslation[]): string {
  return translations.find((tr) => tr.title.trim())?.title.trim() ?? ''
}

/** El elemento tiene algún campo obligatorio sin rellenar. */
function itemIncomplete(item: ResourceItem): boolean {
  return item.translations.some((tr) => isIncompleteTranslation(tr, isMaterial.value))
}

/** El usuario empezó la traducción pero dejó el título vacío. */
function titleMissing(tr: ResourceTranslation): boolean {
  return isIncompleteTranslation(tr, isMaterial.value) && !tr.title.trim()
}

/** El usuario empezó la traducción pero no adjuntó el archivo. */
function fileMissing(tr: ResourceTranslation): boolean {
  return isIncompleteTranslation(tr, isMaterial.value) && !resourceFile(tr, isMaterial.value)
}
</script>
