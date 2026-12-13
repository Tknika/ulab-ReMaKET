<template>
  <div class="stack">
    <div class="flex items-center justify-between">
      <h2 class="font-bold text-xl" style="font-family: var(--font-display)">{{ t('users.title') }}</h2>
      <button class="button-primary text-sm" @click="openCreate">+ {{ t('users.create') }}</button>
    </div>

    <div v-if="error" class="alert">{{ error }}</div>
    <div v-if="success" class="alert-success">{{ success }}</div>

    <!-- Role filter tabs -->
    <div class="flex gap-2 flex-wrap">
      <button
        v-for="tab in tabs"
        :key="tab.value"
        class="text-sm font-semibold px-4 py-2 rounded-xl transition-all duration-150"
        :class="activeTab === tab.value
          ? 'bg-[var(--brand)] text-white'
          : 'text-[var(--muted)] hover:bg-[var(--surface)]'"
        @click="activeTab = tab.value"
      >
        {{ t(tab.label) }}
      </button>
    </div>

    <LoadingSpinner v-if="loading" :size="32" />

    <div v-else class="panel" style="padding: 0; overflow: hidden">
      <table class="data-table">
        <thead>
          <tr>
            <th>{{ t('users.name') }}</th>
            <th>{{ t('users.email') }}</th>
            <th>{{ t('users.role') }}</th>
            <th>{{ t('users.center') }}</th>
            <th>{{ t('users.status') }}</th>
            <th>{{ t('users.linked_accounts') }}</th>
            <th>{{ t('common.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in filteredUsers" :key="u.id">
            <td>{{ u.first_name }} {{ u.last_name }}</td>
            <td>{{ u.email }}</td>
            <td><span class="tag">{{ t(`users.role_${u.role.toLowerCase()}`) }}</span></td>
            <td class="text-sm" style="color: var(--muted)">{{ u.training_center_name ?? '—' }}</td>
            <td>
              <span
                class="text-xs font-semibold px-2 py-1 rounded-lg"
                :style="u.is_active
                  ? 'background: #dcfce7; color: #166534'
                  : 'background: #fee2e2; color: #991b1b'"
              >
                {{ u.is_active ? t('common.active') : t('common.inactive') }}
              </span>
            </td>
            <td>
              <!-- Solo el nombre de cada sistema, con el color de su estado; el estado, en el título. -->
              <div v-if="u.linked_accounts.length" class="flex flex-wrap gap-1">
                <StatusBadge
                  v-for="account in u.linked_accounts"
                  :key="account.provider"
                  :variant="LINKED_ACCOUNT_LEVEL[linkedAccountState(account)]"
                  :label="providerName(account.provider)"
                  :title="accountTitle(account)"
                  :aria-label="accountTitle(account)"
                  role="img"
                />
              </div>
              <span v-else class="text-sm" style="color: var(--muted)">—</span>
            </td>
            <td>
              <div class="flex gap-2">
                <button
                  v-if="u.role !== 'ADMIN' && u.is_active"
                  class="btn-icon"
                  :title="t('users.impersonate')"
                  :aria-label="`${t('users.impersonate')} ${u.first_name} ${u.last_name}`"
                  :disabled="impersonatingId !== null"
                  @click="handleImpersonate(u)"
                >
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 16l-4-4m0 0l4-4m-4 4h14m-5 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h7a3 3 0 013 3v1" transform="matrix(-1 0 0 1 24 0)" />
                  </svg>
                </button>
                <button class="btn-icon" :title="t('common.edit')" @click="openEdit(u)">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z" />
                  </svg>
                </button>
                <button class="btn-icon--danger" :title="t('common.delete')" @click="handleDelete(u.id)">
                  <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                  </svg>
                </button>
              </div>
            </td>
          </tr>
          <tr v-if="filteredUsers.length === 0">
            <td colspan="7" class="text-center py-8" style="color: var(--muted)">{{ t('users.empty') }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Create modal -->
    <ModalShell v-if="showCreateModal" :title="t('users.create')" @close="showCreateModal = false">
      <form class="stack" @submit.prevent="handleCreate">
        <div class="form-grid">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.first_name') }}</label>
            <input v-model="createForm.first_name" type="text" class="field" required />
          </div>
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.last_name') }}</label>
            <input v-model="createForm.last_name" type="text" class="field" required />
          </div>
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('users.email') }}</label>
          <input v-model="createForm.email" type="email" class="field" required />
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('login.password') }}</label>
          <input v-model="createForm.password" type="password" class="field" required />
        </div>
        <div class="form-grid">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('users.role') }}</label>
            <select v-model="createForm.role" class="field" required>
              <option value="ADMIN">{{ t('users.role_admin') }}</option>
              <option value="TEACHER">{{ t('users.role_teacher') }}</option>
              <option value="STUDENT">{{ t('users.role_student') }}</option>
            </select>
          </div>
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.locale') }}</label>
            <select v-model="createForm.locale" class="field">
              <option value="ES">Castellano</option>
              <option value="EU">Euskera</option>
              <option value="EN">English</option>
            </select>
          </div>
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('users.center') }}</label>
          <select v-model="createForm.training_center_id" class="field">
            <option :value="null">—</option>
            <option v-for="c in centers" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </div>
        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary" @click="showCreateModal = false">{{ t('common.cancel') }}</button>
          <button type="submit" class="button-primary" :disabled="formLoading">{{ t('common.save') }}</button>
        </div>
      </form>
    </ModalShell>

    <!-- Edit modal -->
    <ModalShell v-if="editingUser" :title="t('common.edit')" @close="editingUser = null">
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
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('users.email') }}</label>
          <input v-model="editForm.email" type="email" class="field" required />
        </div>
        <div class="form-grid">
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('users.role') }}</label>
            <select v-model="editForm.role" class="field" required>
              <option value="ADMIN">{{ t('users.role_admin') }}</option>
              <option value="TEACHER">{{ t('users.role_teacher') }}</option>
              <option value="STUDENT">{{ t('users.role_student') }}</option>
            </select>
          </div>
          <div class="stack" style="gap: 0.5rem">
            <label class="text-sm font-medium" style="color: var(--muted)">{{ t('students.locale') }}</label>
            <select v-model="editForm.locale" class="field">
              <option value="ES">Castellano</option>
              <option value="EU">Euskera</option>
              <option value="EN">English</option>
            </select>
          </div>
        </div>
        <div class="stack" style="gap: 0.5rem">
          <label class="text-sm font-medium" style="color: var(--muted)">{{ t('users.center') }}</label>
          <select v-model="editForm.training_center_id" class="field">
            <option :value="null">—</option>
            <option v-for="c in centers" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </div>
        <div class="flex items-center gap-2">
          <input id="edit-is-active" v-model="editForm.is_active" type="checkbox" />
          <label for="edit-is-active" class="text-sm font-medium" style="color: var(--muted)">{{ t('common.active') }}</label>
        </div>
        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary" @click="editingUser = null">{{ t('common.cancel') }}</button>
          <button type="submit" class="button-primary" :disabled="formLoading">{{ t('common.save') }}</button>
        </div>
      </form>
    </ModalShell>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { queryKeys } from '@/queries/keys'
import { useRouter } from 'vue-router'
import { useAuth } from '@/composables/useAuth'
import { useLocale } from '@/composables/useLocale'
import { listManagedUsers, createManagedUser, updateManagedUser, deleteManagedUser } from '@/api/users'
import { listCenters } from '@/api/trainingCenters'
import type { LinkedAccountSummary, ManagedUser, Role, Language, ManagedTrainingCenter } from '@/types'
import { apiErrorMessage } from '@/utils/apiError'
import { LINKED_ACCOUNT_LEVEL, linkedAccountState, providerName } from '@/utils/linkedAccounts'
import ModalShell from './ModalShell.vue'
import LoadingSpinner from './LoadingSpinner.vue'
import StatusBadge from './base/StatusBadge.vue'

const { t } = useI18n()
const router = useRouter()
const { startImpersonation } = useAuth()
const { currentLocale } = useLocale()
const impersonatingId = ref<string | null>(null)

// La lista se actualiza sola cuando cambia un usuario (otra persona lo edita,
// cambia su contraseña provisional…).
const queryClient = useQueryClient()
const { data, isPending: loading, error: queryError } = useQuery({
  queryKey: queryKeys.adminUsers,
  queryFn: listManagedUsers,
})
const allUsers = computed<ManagedUser[]>(() => data.value ?? [])
const centers = ref<ManagedTrainingCenter[]>([])
const formLoading = ref(false)
const error = ref<string | null>(null)
const success = ref<string | null>(null)
/** «IsardVDI: Vinculada» (y el motivo, si hay error): lo que el color no dice. */
function accountTitle(account: LinkedAccountSummary): string {
  const state = t(`linked_accounts.status.${linkedAccountState(account)}`)
  const text = `${providerName(account.provider)}: ${state}`
  return account.last_error ? `${text} (${account.last_error})` : text
}

const activeTab = ref<'ALL' | 'ADMIN' | 'TEACHER' | 'STUDENT'>('ALL')
const showCreateModal = ref(false)
const editingUser = ref<ManagedUser | null>(null)

const tabs = [
  { value: 'ALL' as const, label: 'users.all' },
  { value: 'ADMIN' as const, label: 'users.admins' },
  { value: 'TEACHER' as const, label: 'users.teachers' },
  { value: 'STUDENT' as const, label: 'users.role_student' },
]

const emptyCreateForm = () => ({
  first_name: '',
  last_name: '',
  email: '',
  password: '',
  role: 'TEACHER' as Role,
  locale: 'ES' as Language,
  training_center_id: null as string | null,
  is_active: true,
})

const createForm = ref(emptyCreateForm())

const editForm = ref({
  first_name: '',
  last_name: '',
  email: '',
  role: 'TEACHER' as Role,
  locale: 'ES' as Language,
  training_center_id: null as string | null,
  is_active: true,
})

const filteredUsers = computed(() => {
  if (activeTab.value === 'ALL') return allUsers.value
  return allUsers.value.filter((u) => u.role === activeTab.value)
})

function load(): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: queryKeys.adminUsers })
}

watch(queryError, (e) => {
  if (e) error.value = apiErrorMessage(e, t('common.error_generic'))
})

onMounted(async () => {
  try {
    centers.value = await listCenters()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  }
})

function openCreate() {
  createForm.value = emptyCreateForm()
  error.value = null
  success.value = null
  showCreateModal.value = true
}

function openEdit(u: ManagedUser) {
  editingUser.value = u
  editForm.value = {
    first_name: u.first_name,
    last_name: u.last_name,
    email: u.email,
    role: u.role,
    locale: u.locale,
    training_center_id: u.training_center_id,
    is_active: u.is_active,
  }
  error.value = null
  success.value = null
}

async function handleCreate() {
  formLoading.value = true
  error.value = null
  try {
    await createManagedUser(createForm.value)
    showCreateModal.value = false
    success.value = t('students.created')
    await load()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    formLoading.value = false
  }
}

async function handleUpdate() {
  if (!editingUser.value) return
  formLoading.value = true
  error.value = null
  try {
    await updateManagedUser(editingUser.value.id, editForm.value)
    editingUser.value = null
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
  error.value = null
  try {
    await deleteManagedUser(id)
    success.value = t('students.deleted')
    await load()
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('common.error_generic'))
  }
}

async function handleImpersonate(u: ManagedUser) {
  impersonatingId.value = u.id
  error.value = null
  try {
    await startImpersonation(u.id, 'admin/users')
    await router.push(`/${currentLocale.value}/dashboard`)
  } catch (e: unknown) {
    error.value = apiErrorMessage(e, t('impersonation.start_error'))
  } finally {
    impersonatingId.value = null
  }
}
</script>
