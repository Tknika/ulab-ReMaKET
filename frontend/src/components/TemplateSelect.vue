<template>
  <div ref="root" class="template-select" @focusout="onFocusOut">
    <label :for="inputId" class="text-sm font-medium" style="color: var(--muted)">
      {{ t('teacher_mockups.isard_template') }}
    </label>

    <div class="template-select__control">
      <input
        :id="inputId"
        ref="input"
        type="text"
        class="field"
        role="combobox"
        autocomplete="off"
        aria-autocomplete="list"
        :aria-expanded="open"
        :aria-controls="listId"
        :aria-activedescendant="activeOptionId"
        :aria-describedby="hintId"
        :placeholder="t('teacher_mockups.template_placeholder')"
        :value="inputValue"
        :disabled="disabled"
        @focus="openList"
        @click="openList"
        @input="onInput"
        @keydown="onKeydown"
      />
      <button
        v-if="templateId && !disabled"
        type="button"
        class="template-select__clear"
        :aria-label="t('teacher_mockups.template_clear')"
        @click="clear"
      >
        ×
      </button>

      <ul v-show="open" :id="listId" role="listbox" class="template-select__list" :aria-label="t('teacher_mockups.isard_template')">
        <li
          v-for="(tpl, index) in filtered"
          :id="optionId(index)"
          :key="tpl.id"
          role="option"
          class="template-select__option"
          :class="{ 'is-active': index === activeIndex }"
          :aria-selected="tpl.id === templateId"
          @mousedown.prevent
          @click="choose(tpl)"
          @mousemove="activeIndex = index"
        >
          <span class="template-select__name">{{ tpl.name }}</span>
          <span v-if="details(tpl)" class="template-select__details">{{ details(tpl) }}</span>
        </li>
      </ul>
    </div>

    <p :id="hintId" class="text-sm" style="color: var(--muted)">
      {{ t('teacher_mockups.template_hint') }}
    </p>

    <div v-if="open" class="template-select__status">
      <p v-if="loading" role="status">{{ t('teacher_mockups.template_loading') }}</p>
      <div v-else-if="error" role="alert" class="template-select__error">
        <span>{{ error }}</span>
        <button type="button" class="template-select__retry" @click="refetch()">
          {{ t('teacher_mockups.template_retry') }}
        </button>
      </div>
      <p v-else-if="templates && filtered.length === 0" role="status">
        {{ t('teacher_mockups.template_no_results') }}
      </p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery } from '@tanstack/vue-query'
import { listIsardTemplates } from '@/api/mockups'
import { queryKeys } from '@/queries/keys'
import { apiErrorMessage } from '@/utils/apiError'
import type { IsardTemplate } from '@/types'

const props = defineProps<{
  templateId: string | null
  templateName: string | null
  disabled?: boolean
}>()

const emit = defineEmits<{ select: [template: IsardTemplate | null] }>()

const { t } = useI18n()

const base = `template-select-${useId()}`
const inputId = `${base}-input`
const listId = `${base}-list`
const hintId = `${base}-hint`
const optionId = (index: number) => `${base}-option-${index}`

const root = ref<HTMLElement | null>(null)
const input = ref<HTMLInputElement | null>(null)
const open = ref(false)
const query = ref('')
// Se piden al abrir la lista por primera vez; después, isard-worker avisa
// cuando cambia el catálogo (una plantilla nueva, renombrada o borrada).
const wanted = ref(false)
const { data: templates, isLoading: loading, error: loadError, refetch } = useQuery({
  queryKey: queryKeys.isardTemplates,
  queryFn: listIsardTemplates,
  enabled: wanted,
})
const error = computed(() =>
  loadError.value ? apiErrorMessage(loadError.value, t('teacher_mockups.template_load_error')) : null,
)
const activeIndex = ref(0)

// Cerrado muestra el nombre guardado, que no depende de que IsardVDI responda.
const inputValue = computed(() => (open.value ? query.value : (props.templateName ?? '')))

const filtered = computed(() => {
  const all = templates.value ?? []
  const q = query.value.trim().toLocaleLowerCase()
  if (!q) return all
  return all.filter((tpl) =>
    [tpl.name, tpl.description, tpl.owner].some((v) => (v ?? '').toLocaleLowerCase().includes(q)),
  )
})

const activeOptionId = computed(() =>
  open.value && filtered.value.length > 0 ? optionId(activeIndex.value) : undefined,
)

function details(tpl: IsardTemplate): string {
  return tpl.owner
}

function openList() {
  if (props.disabled || open.value) return
  open.value = true
  query.value = ''
  wanted.value = true
  const selected = filtered.value.findIndex((tpl) => tpl.id === props.templateId)
  activeIndex.value = selected >= 0 ? selected : 0
}

function close() {
  open.value = false
  query.value = ''
}

function onInput(event: Event) {
  query.value = (event.target as HTMLInputElement).value
  activeIndex.value = 0
}

function choose(tpl: IsardTemplate) {
  emit('select', tpl)
  close()
}

function clear() {
  emit('select', null)
  close()
  input.value?.focus()
}

function onKeydown(event: KeyboardEvent) {
  const last = filtered.value.length - 1
  switch (event.key) {
    case 'ArrowDown':
      event.preventDefault()
      if (!open.value) return openList()
      activeIndex.value = Math.min(activeIndex.value + 1, Math.max(last, 0))
      break
    case 'ArrowUp':
      event.preventDefault()
      if (!open.value) return openList()
      activeIndex.value = Math.max(activeIndex.value - 1, 0)
      break
    case 'Enter':
      // Con la lista abierta, Enter elige y no envía el formulario.
      if (open.value) {
        event.preventDefault()
        const tpl = filtered.value[activeIndex.value]
        if (tpl) choose(tpl)
      }
      break
    case 'Escape':
      if (open.value) {
        event.preventDefault()
        close()
      }
      break
  }
}

function onFocusOut(event: FocusEvent) {
  const next = event.relatedTarget as Node | null
  if (!next || !root.value?.contains(next)) close()
}
</script>

<style scoped>
.template-select {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}
.template-select__control {
  position: relative;
}
.template-select__control .field {
  padding-right: 2.25rem;
}
.template-select__clear {
  position: absolute;
  inset-block: 0;
  right: 0.5rem;
  padding: 0 0.5rem;
  font-size: 1.25rem;
  line-height: 1;
  color: var(--muted);
}
.template-select__list {
  position: absolute;
  z-index: 20;
  inset-inline: 0;
  top: 100%;
  max-height: 16rem;
  overflow-y: auto;
  margin: 0.25rem 0 0;
  padding: 0.25rem;
  list-style: none;
  background: var(--surface-strong);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
}
.template-select__list:empty {
  display: none;
}
.template-select__option {
  display: flex;
  flex-direction: column;
  padding: 0.5rem 0.75rem;
  border-radius: 0.5rem;
  cursor: pointer;
}
.template-select__option.is-active {
  background: var(--brand-soft);
}
.template-select__option[aria-selected='true'] .template-select__name {
  color: var(--brand);
}
.template-select__name {
  font-weight: 600;
  color: var(--ink);
}
.template-select__details {
  font-size: 0.8rem;
  color: var(--muted);
}
.template-select__status {
  font-size: 0.875rem;
  color: var(--muted);
}
.template-select__error {
  display: flex;
  gap: 0.75rem;
  align-items: center;
  color: #9b1c1c;
}
.template-select__retry {
  text-decoration: underline;
  color: var(--brand);
}
</style>
