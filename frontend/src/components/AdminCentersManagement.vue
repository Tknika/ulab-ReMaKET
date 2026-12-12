<template>
  <div class="stack">
    <div class="flex items-center justify-between">
      <h2 class="font-bold text-xl" style="font-family: var(--font-display)">{{ t('centers.title') }}</h2>
      <button class="button-primary text-sm" @click="showCreateModal = true">
        + {{ t('centers.add') }}
      </button>
    </div>

    <div v-if="error" class="alert">{{ error }}</div>
    <div v-if="success" class="alert-success">{{ success }}</div>

    <LoadingSpinner v-if="loading" :size="32" />

    <div v-else class="panel" style="padding: 0; overflow: hidden">
      <table class="data-table">
        <thead>
          <tr>
            <th>{{ t('centers.name') }}</th>
            <th>{{ t('centers.code') }}</th>
            <th>{{ t('centers.description') }}</th>
            <th>{{ t('common.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="center in centers" :key="center.id">
            <td>{{ center.name }}</td>
            <td><span class="tag">{{ center.code }}</span></td>
            <td class="text-sm" style="color: var(--muted)">{{ center.description ?? '—' }}</td>
            <td>
              <div class="flex gap-2">
                <button class="btn-icon" @click="startEdit(center)">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z" />
                  </svg>
                </button>
                <button class="btn-icon--danger" @click="handleDelete(center.id)">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                  </svg>
                </button>
              </div>
            </td>
          </tr>
          <tr v-if="centers.length === 0">
            <td colspan="4" class="text-center py-8" style="color: var(--muted)">{{ t('centers.empty') }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Create/Edit modal -->
    <ModalShell
      v-if="showCreateModal || editingCenter"
      :title="editingCenter ? t('centers.edit') : t('centers.add')"
      @close="closeModal"
    >
      <form class="stack" @submit.prevent="editingCenter ? handleUpdate() : handleCreate()">
        <div class="form-grid">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('centers.name') }}</label>
            <input v-model="form.name" type="text" class="field" required />
          </div>
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('centers.code') }}</label>
            <input v-model="form.code" type="text" class="field" required />
          </div>
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('centers.description') }}</label>
          <input v-model="form.description" type="text" class="field" />
        </div>
        <div class="form-grid">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('centers.logo_url') }}</label>
            <FileUpload v-model="form.logo_url" type="image" />
          </div>
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('centers.website_url') }}</label>
            <input v-model="form.website_url" type="url" class="field" />
          </div>
        </div>
        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary" @click="closeModal">{{ t('common.cancel') }}</button>
          <button type="submit" class="button-primary" :disabled="formLoading">{{ t('common.save') }}</button>
        </div>
      </form>
    </ModalShell>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { listCenters, createCenter, updateCenter, deleteCenter } from '@/api/trainingCenters'
import type { ManagedTrainingCenter } from '@/types'
import { useCrud } from '@/composables/useCrud'
import ModalShell from './ModalShell.vue'
import LoadingSpinner from './LoadingSpinner.vue'
import FileUpload from './FileUpload.vue'

const { t } = useI18n()

type CenterInput = {
  name: string
  code: string
  description: string | null
  logo_url: string | null
  website_url: string | null
}

const {
  items: centers,
  loading,
  saving: formLoading,
  error,
  success,
  load,
  save,
  destroy,
} = useCrud<ManagedTrainingCenter, CenterInput>({
  list: listCenters,
  create: createCenter,
  update: updateCenter,
  remove: deleteCenter,
  messages: {
    created: t('centers.created'),
    updated: t('centers.updated'),
    deleted: t('centers.deleted'),
  },
  fallbackError: t('common.error_generic'),
  confirmDelete: () => confirm(t('common.confirm_delete')),
})

const showCreateModal = ref(false)
const editingCenter = ref<ManagedTrainingCenter | null>(null)

const emptyForm = (): CenterInput => ({
  name: '',
  code: '',
  description: null,
  logo_url: null,
  website_url: null,
})

const form = ref<CenterInput>(emptyForm())

onMounted(load)

function closeModal() {
  showCreateModal.value = false
  editingCenter.value = null
  form.value = emptyForm()
}

async function handleCreate() {
  const ok = await save(null, { ...form.value })
  if (ok) closeModal()
}

function startEdit(center: ManagedTrainingCenter) {
  editingCenter.value = center
  form.value = {
    name: center.name,
    code: center.code,
    description: center.description,
    logo_url: center.logo_url,
    website_url: center.website_url,
  }
}

async function handleUpdate() {
  if (!editingCenter.value) return
  const ok = await save(editingCenter.value.id, { ...form.value })
  if (ok) closeModal()
}

async function handleDelete(id: string) {
  await destroy(id)
}
</script>
