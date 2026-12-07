<template>
  <section v-if="accounts.length" class="panel stack" aria-labelledby="linked-accounts-title">
    <h2 id="linked-accounts-title" class="font-bold text-lg" style="font-family: var(--font-display)">
      {{ t('linked_accounts.title') }}
    </h2>
    <div v-if="message" class="alert-success" role="status">{{ message }}</div>

    <div v-for="account in accounts" :key="account.provider" class="linked-account">
      <div class="linked-account__main">
        <div class="linked-account__name">
          <span class="font-semibold">{{ providerName(account.provider) }}</span>
          <StatusBadge :variant="badge(account).variant" :label="badge(account).label" />
          <span
            class="linked-account__info"
            tabindex="0"
            role="img"
            :aria-label="t('linked_accounts.password_note')"
            :title="t('linked_accounts.password_note')"
          >
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
              <path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clip-rule="evenodd" />
            </svg>
          </span>
        </div>
        <p class="text-sm" style="color: var(--muted)">
          {{ t('linked_accounts.username') }}: <span class="font-medium" style="color: var(--ink)">{{ account.username }}</span>
        </p>
        <p v-if="hint(account)" class="text-sm" style="color: var(--muted)">{{ hint(account) }}</p>
      </div>
      <div class="linked-account__actions">
        <p v-if="canSync(account) && isImpersonating" class="text-sm" style="color: var(--muted)">
          {{ t('impersonation.sync_blocked') }}
        </p>
        <button
          v-else-if="canSync(account)"
          type="button"
          class="button-secondary"
          @click="openSync(account.provider)"
        >
          {{ t('linked_accounts.sync') }}
        </button>
        <a
          v-if="account.login_url && account.status === 'LINKED'"
          :href="account.login_url"
          target="_blank"
          rel="noopener noreferrer"
          class="button-access"
        >
          {{ t('linked_accounts.open', { provider: providerName(account.provider) }) }}
        </a>
      </div>
    </div>

    <ModalShell v-if="syncProvider" :title="t('linked_accounts.sync_title')" max-width="28rem" @close="closeSync">
      <form class="stack" @submit.prevent="submitSync">
        <p class="text-sm" style="color: var(--muted)">
          {{ t('linked_accounts.sync_help', { provider: providerName(syncProvider) }) }}
        </p>
        <div v-if="syncError" class="alert" role="alert">{{ syncError }}</div>
        <div class="stack" style="gap: 0.5rem">
          <label for="linked-sync-password" class="text-sm font-medium" style="color: var(--muted)">
            {{ t('linked_accounts.sync_password') }}
          </label>
          <PasswordInput id="linked-sync-password" v-model="syncPassword" autocomplete="current-password" :required="true" />
        </div>
        <div class="flex gap-3 justify-end">
          <button type="button" class="button-secondary" @click="closeSync">{{ t('common.cancel') }}</button>
          <button type="submit" class="button-primary" :disabled="syncing">
            {{ syncing ? t('common.saving') : t('linked_accounts.sync') }}
          </button>
        </div>
      </form>
    </ModalShell>
  </section>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { listMyLinkedAccounts, syncLinkedAccount } from '@/api/users'
import { useAuth } from '@/composables/useAuth'
import type { LinkedAccount } from '@/types'
import { apiErrorMessage } from '@/utils/apiError'
import ModalShell from './ModalShell.vue'
import PasswordInput from './PasswordInput.vue'
import StatusBadge from './base/StatusBadge.vue'

const { t } = useI18n()
const { isImpersonating } = useAuth()

const accounts = ref<LinkedAccount[]>([])
const message = ref<string | null>(null)
const syncProvider = ref<string | null>(null)
const syncPassword = ref('')
const syncError = ref<string | null>(null)
const syncing = ref(false)

const PROVIDERS: Record<string, string> = { isard: 'IsardVDI' }
const POLL_MS = 3000
const POLL_MAX = 20
let pollTimer: ReturnType<typeof setTimeout> | undefined
let polls = 0

function providerName(provider: string): string {
  return PROVIDERS[provider] ?? provider
}

function badge(account: LinkedAccount): { variant: 'ok' | 'warn' | 'danger' | 'neutral'; label: string } {
  if (account.syncing) return { variant: 'warn', label: t('linked_accounts.status.syncing') }
  switch (account.status) {
    case 'LINKED':
      return { variant: 'ok', label: t('linked_accounts.status.linked') }
    case 'ERROR':
      return { variant: 'danger', label: t('linked_accounts.status.error') }
    case 'DISABLED':
      return { variant: 'neutral', label: t('linked_accounts.status.disabled') }
    default:
      return { variant: 'warn', label: t('linked_accounts.status.needs_password') }
  }
}

function hint(account: LinkedAccount): string | null {
  if (account.syncing) return null
  if (account.status === 'NEEDS_PASSWORD') return t('linked_accounts.hint.needs_password')
  if (account.status === 'ERROR') return t('linked_accounts.hint.error')
  return null
}

function canSync(account: LinkedAccount): boolean {
  return !account.syncing && (account.status === 'NEEDS_PASSWORD' || account.status === 'ERROR')
}

async function load() {
  try {
    accounts.value = await listMyLinkedAccounts()
  } catch {
    accounts.value = []
  }
  schedulePoll()
}

// Mientras haya una contraseña en cola, se consulta hasta que el worker la aplique.
function schedulePoll() {
  clearTimeout(pollTimer)
  if (accounts.value.some((a) => a.syncing) && polls < POLL_MAX) {
    polls += 1
    pollTimer = setTimeout(load, POLL_MS)
  }
}

function openSync(provider: string) {
  syncProvider.value = provider
  syncPassword.value = ''
  syncError.value = null
}

function closeSync() {
  syncProvider.value = null
  syncPassword.value = ''
}

async function submitSync() {
  if (!syncProvider.value) return
  syncing.value = true
  syncError.value = null
  try {
    await syncLinkedAccount(syncProvider.value, { password: syncPassword.value })
    closeSync()
    message.value = t('linked_accounts.sync_started')
    polls = 0
    await load()
  } catch (e: unknown) {
    syncError.value = apiErrorMessage(e, t('common.error_generic'))
  } finally {
    syncing.value = false
  }
}

onMounted(load)
onBeforeUnmount(() => clearTimeout(pollTimer))
</script>

<style scoped>
.linked-account {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding-top: 0.75rem;
  border-top: 1px solid var(--line);
}
.linked-account__main {
  display: grid;
  gap: 0.25rem;
  min-width: 0;
}
.linked-account__name {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}
.linked-account__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem;
}
/* Discreto a propósito: la contraseña se gestiona desde ReMaKET. */
.linked-account__info {
  display: inline-flex;
  width: 0.875rem;
  height: 0.875rem;
  color: var(--muted);
  opacity: 0.6;
  cursor: help;
}
.linked-account__info:hover,
.linked-account__info:focus-visible {
  opacity: 1;
}
</style>
