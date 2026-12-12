import type { LinkedAccountStatus } from '@/types'

/** Nombre visible de cada sistema externo con cuentas vinculadas. */
const PROVIDERS: Record<string, string> = { isard: 'IsardVDI' }

export function providerName(provider: string): string {
  return PROVIDERS[provider] ?? provider
}

/**
 * Estado que se muestra de una cuenta vinculada (clave de
 * `linked_accounts.status.*`): una contraseña en cola manda sobre el resto.
 * Lo comparten el perfil y la lista de usuarios de la administración.
 */
export type LinkedAccountState = 'syncing' | 'linked' | 'error' | 'disabled' | 'needs_password'

export function linkedAccountState(account: { status: LinkedAccountStatus; syncing: boolean }): LinkedAccountState {
  if (account.syncing) return 'syncing'
  switch (account.status) {
    case 'LINKED':
      return 'linked'
    case 'ERROR':
      return 'error'
    case 'DISABLED':
      return 'disabled'
    default:
      return 'needs_password'
  }
}

export const LINKED_ACCOUNT_LEVEL: Record<LinkedAccountState, 'ok' | 'warn' | 'danger' | 'neutral'> = {
  syncing: 'warn',
  linked: 'ok',
  error: 'danger',
  disabled: 'neutral',
  needs_password: 'warn',
}
