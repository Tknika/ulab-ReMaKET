<template>
  <select :id="inputId" v-model="model" class="field">
    <option v-for="lang in languages" :key="lang.value" :value="lang.value">
      {{ t(lang.labelKey) }}
    </option>
  </select>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'

const model = defineModel<string>({ required: true })

defineProps<{
  inputId?: string
}>()

const { t } = useI18n()

const languages = [
  { value: 'EU', labelKey: 'teacher_mockups.language_eu' },
  { value: 'ES', labelKey: 'teacher_mockups.language_es' },
  { value: 'EN', labelKey: 'teacher_mockups.language_en' },
]
</script>
