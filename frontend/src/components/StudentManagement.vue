<template>
  <div class="stack">
    <div class="flex items-center justify-between">
      <h2 class="font-bold text-xl" style="font-family: var(--font-display)">{{ t('students.title') }}</h2>
      <div class="flex items-center gap-3">
        <input
          ref="importInputRef"
          type="file"
          accept=".csv,text/csv,.txt,.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          class="sr-only"
          @change="handleImportFile"
        />
        <button class="button-secondary text-sm" :disabled="importing" @click="openImportDialog">
          {{ importing ? t('common.loading') : t('students.import_csv') }}
        </button>
        <button class="button-primary text-sm" @click="showCreateModal = true">
          + {{ t('students.add') }}
        </button>
      </div>
    </div>

    <div class="flex flex-wrap items-center gap-3 text-sm" style="color: var(--muted)">
      <span>{{ t('students.import_help') }}</span>
      <a
        href="/templates/plantilla-importacion-alumnos.xlsx"
        download
        class="font-semibold no-underline"
        style="color: var(--brand)"
      >
        {{ t('students.download_template') }}
      </a>
    </div>

    <div v-if="error" class="alert">{{ error }}</div>
    <div v-if="success" class="alert-success">{{ success }}</div>

    <LoadingSpinner v-if="loading" :size="32" />

    <div v-else class="panel" style="padding: 0; overflow: hidden">
      <table class="data-table">
        <thead>
          <tr>
            <th>{{ t('students.name') }}</th>
            <th>{{ t('students.email') }}</th>
            <th>{{ t('students.locale') }}</th>
            <th>{{ t('students.status') }}</th>
            <th>{{ t('common.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="student in students" :key="student.id">
            <td>{{ student.first_name }} {{ student.last_name }}</td>
            <td>{{ student.email }}</td>
            <td><span class="tag">{{ student.locale }}</span></td>
            <td>
              <span :class="student.is_active ? 'tag' : 'tag text-gray-500'" style="background: var(--line)">
                {{ student.is_active ? t('common.active') : t('common.inactive') }}
              </span>
              <span v-if="student.must_change_password" class="tag text-amber-700 ml-1" style="background: #fef3c7; font-size: 0.7rem;">
                {{ t('students.pending_pwd_change') }}
              </span>
            </td>
            <td>
              <div class="flex gap-2">
                <button
                  v-if="student.is_active"
                  class="btn-icon"
                  :title="t('students.impersonate')"
                  :aria-label="`${t('students.impersonate')} ${student.first_name} ${student.last_name}`"
                  :disabled="impersonatingId !== null"
                  @click="handleImpersonate(student)"
                >
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 16l-4-4m0 0l4-4m-4 4h14m-5 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h7a3 3 0 013 3v1" transform="matrix(-1 0 0 1 24 0)" />
                  </svg>
                </button>
                <button class="btn-icon" :title="t('students.change_password')" @click="startPasswordChange(student)">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 7a2 2 0 012 2m4 0a6 6 0 01-7.743 5.743L11 17H9v2H7v2H4a1 1 0 01-1-1v-2.586a1 1 0 01.293-.707l5.964-5.964A6 6 0 1121 9z" />
                  </svg>
                </button>
                <button class="btn-icon" :title="t('common.edit')" @click="startEdit(student)">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z" />
                  </svg>
                </button>
                <button class="btn-icon--danger" :title="t('common.delete')" @click="handleDelete(student.id)">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                  </svg>
                </button>
              </div>
            </td>
          </tr>
          <tr v-if="students.length === 0">
            <td colspan="5" class="text-center py-8" style="color: var(--muted)">{{ t('students.empty') }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Create modal -->
    <ModalShell v-if="showCreateModal" :title="t('students.add')" @close="showCreateModal = false">
      <form class="stack" @submit.prevent="handleCreate">
        <div class="form-grid">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.first_name') }}</label>
            <input v-model="form.first_name" type="text" class="field" required />
          </div>
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.last_name') }}</label>
            <input v-model="form.last_name" type="text" class="field" required />
          </div>
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('login.email') }}</label>
          <input v-model="form.email" type="email" class="field" required />
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('login.password') }}</label>
          <PasswordInput v-model="form.password" autocomplete="new-password" :required="true" />
          <p class="text-xs" style="color: var(--muted)">{{ t('password_policy.hint') }}</p>
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.locale') }}</label>
          <select v-model="form.locale" class="field">
            <option value="ES">Castellano</option>
            <option value="EU">Euskera</option>
            <option value="EN">English</option>
          </select>
        </div>
        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary" @click="showCreateModal = false">{{ t('common.cancel') }}</button>
          <button type="submit" class="button-primary" :disabled="formLoading">{{ t('common.save') }}</button>
        </div>
      </form>
    </ModalShell>

    <!-- Edit modal -->
    <ModalShell v-if="editingStudent" :title="t('students.edit')" @close="editingStudent = null">
      <form class="stack" @submit.prevent="handleUpdate">
        <div class="form-grid">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.first_name') }}</label>
            <input v-model="editForm.first_name" type="text" class="field" required />
          </div>
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.last_name') }}</label>
            <input v-model="editForm.last_name" type="text" class="field" required />
          </div>
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('login.email') }}</label>
          <input v-model="editForm.email" type="email" class="field" required />
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.locale') }}</label>
          <select v-model="editForm.locale" class="field">
            <option value="ES">Castellano</option>
            <option value="EU">Euskera</option>
            <option value="EN">English</option>
          </select>
        </div>
        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary" @click="editingStudent = null">{{ t('common.cancel') }}</button>
          <button type="submit" class="button-primary" :disabled="formLoading">{{ t('common.save') }}</button>
        </div>
      </form>
    </ModalShell>

    <!-- Change password modal -->
    <ModalShell v-if="changingPasswordStudent" :title="t('students.change_password')" @close="changingPasswordStudent = null">
      <form class="stack" @submit.prevent="handlePasswordChange">
        <p class="text-sm" style="color: var(--muted)">
          {{ changingPasswordStudent.first_name }} {{ changingPasswordStudent.last_name }}
        </p>
        <p class="text-xs" style="color: var(--muted); background: var(--line); padding: 0.5rem 0.75rem; border-radius: 0.375rem;">
          {{ t('password_policy.hint') }}
        </p>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.new_password') }}</label>
          <PasswordInput v-model="pwdForm.new_password" autocomplete="new-password" :required="true" />
        </div>
        <label class="flex items-center gap-2 text-sm cursor-pointer">
          <input v-model="pwdForm.force_change_password" type="checkbox" class="rounded" />
          {{ t('students.force_change_on_login') }}
        </label>
        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary" @click="changingPasswordStudent = null">{{ t('common.cancel') }}</button>
          <button type="submit" class="button-primary" :disabled="formLoading">{{ t('common.save') }}</button>
        </div>
      </form>
    </ModalShell>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { queryKeys } from '@/queries/keys'
import {
  listMyStudents,
  createStudent,
  updateStudent,
  deleteStudent,
  importStudentsCsv,
  changeStudentPassword,
} from '@/api/users'
import { readSheet, type Row } from 'read-excel-file/browser'
import PasswordInput from './PasswordInput.vue'
import { validatePassword } from '@/utils/password'
import type { ManagedUser, Language, Role } from '@/types'
import { apiErrorMessage } from '@/utils/apiError'
import { useAuth } from '@/composables/useAuth'
import { useLocale } from '@/composables/useLocale'
import ModalShell from './ModalShell.vue'
import LoadingSpinner from './LoadingSpinner.vue'

const { t } = useI18n()
const router = useRouter()
const { startImpersonation } = useAuth()
const { currentLocale } = useLocale()
const impersonatingId = ref<string | null>(null)
// La lista se actualiza sola cuando otra persona (u otra pestaña) da de alta,
// edita o elimina alumnado del centro.
const queryClient = useQueryClient()
const { data, isPending: loading } = useQuery({ queryKey: queryKeys.centerStudents, queryFn: listMyStudents })
const students = computed<ManagedUser[]>(() => data.value ?? [])
const formLoading = ref(false)
const importing = ref(false)
const error = ref<string | null>(null)
const success = ref<string | null>(null)
const showCreateModal = ref(false)
const editingStudent = ref<ManagedUser | null>(null)
const changingPasswordStudent = ref<ManagedUser | null>(null)
const importInputRef = ref<HTMLInputElement | null>(null)

const emptyForm = () => ({
  first_name: '',
  last_name: '',
  email: '',
  password: '',
  locale: 'ES' as Language,
})

const emptyPwdForm = () => ({
  new_password: '',
  force_change_password: true,
})

const form = ref(emptyForm())
const editForm = ref({
  first_name: '',
  last_name: '',
  email: '',
  role: 'STUDENT' as Role,
  locale: 'ES' as Language,
  training_center_id: null as string | null,
  is_active: true,
})
const pwdForm = ref(emptyPwdForm())

/** Entra como el alumno, en solo lectura, para ver lo que ve él. */
async function handleImpersonate(student: ManagedUser) {
  impersonatingId.value = student.id
  error.value = null
  try {
    await startImpersonation(student.id, 'students')
    await router.push(`/${currentLocale.value}/dashboard`)
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('impersonation.start_error'))
  } finally {
    impersonatingId.value = null
  }
}

function load(): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: queryKeys.centerStudents })
}

function openImportDialog() {
  importInputRef.value?.click()
}

function escapeCsvValue(value: unknown): string {
  if (value === null || value === undefined) return ''
  const text = value instanceof Date ? value.toISOString() : String(value)
  if (!/[",\n;]/.test(text)) return text
  return `"${text.replace(/"/g, '""')}"`
}

async function handleImportFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  importing.value = true
  error.value = null
  try {
    const lowerName = file.name.toLowerCase()
    let content: string

    if (lowerName.endsWith('.xlsx')) {
      const rows = await readSheet(file)
      if (rows.length === 0) {
        throw new Error('empty-workbook')
      }
      content = rows
        .filter((row: Row) => row.some((cell) => cell !== null && cell !== undefined && String(cell).trim() !== ''))
        .map((row: Row) => row.map((cell) => escapeCsvValue(cell)).join(','))
        .join('\n')
    } else {
      content = await file.text()
    }

    const result = await importStudentsCsv(content)
    success.value = t('students.import_result', {
      created: result.created_count,
      skipped: result.skipped_count,
    })
    await load()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('students.import_file_error'))
  } finally {
    importing.value = false
    if (importInputRef.value) importInputRef.value.value = ''
  }
}

async function handleCreate() {
  const policyError = validatePassword(form.value.password)
  if (policyError) {
    error.value = t(policyError)
    return
  }
  formLoading.value = true
  error.value = null
  try {
    await createStudent(form.value)
    form.value = emptyForm()
    showCreateModal.value = false
    success.value = t('students.created')
    await load()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    formLoading.value = false
  }
}

function startEdit(student: ManagedUser) {
  editingStudent.value = student
  editForm.value = {
    first_name: student.first_name,
    last_name: student.last_name,
    email: student.email,
    role: student.role,
    locale: student.locale,
    training_center_id: student.training_center_id,
    is_active: student.is_active,
  }
}

async function handleUpdate() {
  if (!editingStudent.value) return
  formLoading.value = true
  error.value = null
  try {
    await updateStudent(editingStudent.value.id, editForm.value)
    editingStudent.value = null
    success.value = t('students.updated')
    await load()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    formLoading.value = false
  }
}

async function handleDelete(id: string) {
  if (!confirm(t('common.confirm_delete'))) return
  try {
    await deleteStudent(id)
    success.value = t('students.deleted')
    await load()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  }
}

function startPasswordChange(student: ManagedUser) {
  changingPasswordStudent.value = student
  pwdForm.value = emptyPwdForm()
  error.value = null
}

async function handlePasswordChange() {
  if (!changingPasswordStudent.value) return
  const policyError = validatePassword(pwdForm.value.new_password)
  if (policyError) {
    error.value = t(policyError)
    return
  }
  formLoading.value = true
  error.value = null
  try {
    await changeStudentPassword(changingPasswordStudent.value.id, pwdForm.value)
    changingPasswordStudent.value = null
    success.value = t('students.password_changed')
    await load()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    formLoading.value = false
  }
}
</script>
