<template>
  <div class="stack" style="gap: 0.5rem">
    <!-- Current value preview -->
    <div v-if="modelValue && type === 'image'" style="display:flex;align-items:center;gap:0.75rem">
      <img
        :src="previewUrl ?? undefined"
        alt="preview"
        style="width:64px;height:64px;object-fit:cover;border-radius:8px;border:1px solid var(--line);background:#fff"
      />
      <button type="button" class="btn-icon--danger" :title="t('common.delete')" @click="clear">
        <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>
    </div>
    <div v-else-if="modelValue && type === 'pdf'" style="display:flex;align-items:center;gap:0.75rem">
      <a :href="previewUrl ?? undefined" target="_blank" rel="noopener noreferrer" class="text-sm no-underline" style="color:var(--brand)">
        📄 {{ t('upload.view_file') }}
      </a>
      <button type="button" class="btn-icon--danger" :title="t('common.delete')" @click="clear">
        <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>
    </div>

    <!-- Upload button -->
    <div style="display:flex;align-items:center;gap:0.75rem;flex-wrap:wrap">
      <label
        :class="uploading ? 'button-secondary opacity-60 cursor-not-allowed' : 'button-secondary cursor-pointer'"
        style="font-size:0.875rem;display:inline-flex;align-items:center;gap:0.4rem"
      >
        <svg v-if="uploading" class="h-4 w-4 animate-spin" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
          <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
          <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z"/>
        </svg>
        <svg v-else xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
        </svg>
        {{ uploading ? t('common.loading') : (type === 'pdf' ? t('upload.select_pdf') : t('upload.select_image')) }}
        <input
          ref="inputRef"
          type="file"
          :accept="acceptAttr"
          class="sr-only"
          :disabled="uploading"
          @change="handleFileChange"
        />
      </label>
      <span v-if="uploadError" class="text-xs" style="color:#dc2626">{{ uploadError }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { uploadFile } from '@/api/uploads'
import { resolveAppFileUrl } from '@/utils/files'
import { apiErrorMessage } from '@/utils/apiError'

const props = defineProps<{
  modelValue: string | null
  type: 'image' | 'pdf'
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string | null]
}>()

const { t } = useI18n()
const uploading = ref(false)
const uploadError = ref<string | null>(null)
const inputRef = ref<HTMLInputElement | null>(null)

const acceptAttr = computed(() =>
  props.type === 'pdf'
    ? 'application/pdf'
    : 'image/jpeg,image/png,image/webp,image/svg+xml'
)
const previewUrl = computed(() => resolveAppFileUrl(props.modelValue))

async function handleFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  const maxMb = Number(import.meta.env.VITE_MAX_UPLOAD_SIZE_MB) || 50
  if (file.size > maxMb * 1024 * 1024) {
    uploadError.value = t('upload.file_too_large', { max: maxMb })
    if (inputRef.value) inputRef.value.value = ''
    return
  }

  uploading.value = true
  uploadError.value = null
  try {
    const url = await uploadFile(file)
    emit('update:modelValue', url)
  } catch (e: unknown) {
    uploadError.value = apiErrorMessage(e, t('upload.error'))
  } finally {
    uploading.value = false
    if (inputRef.value) inputRef.value.value = ''
  }
}

function clear() {
  emit('update:modelValue', null)
}
</script>
