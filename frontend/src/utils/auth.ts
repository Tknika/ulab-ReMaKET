const TOKEN_KEY = 'remaket_token'
/**
 * Sesión de suplantación de esta pestaña (sessionStorage): mientras existe,
 * sustituye al token propio, que sigue intacto en localStorage para volver a
 * él. Así cada pestaña puede actuar como un usuario distinto.
 */
const IMPERSONATION_KEY = 'remaket_impersonation'

export interface Impersonation {
  token: string
  /** ISO 8601: a partir de entonces la API rechaza el token. */
  expires_at: string
  /** Solo lectura (la del profesorado): la API rechaza cualquier cambio. */
  read_only?: boolean
  /** Ruta sin el idioma (p. ej. `students`) a la que se vuelve al terminar. */
  return_to?: string
}

/** Pantalla a la que se vuelve al terminar la suplantación. */
export function impersonationReturnPath(locale: string, impersonation: Impersonation | null): string {
  return `/${locale}/${impersonation?.return_to ?? 'admin/users'}`
}

function read<T>(storage: Storage, key: string): T | null {
  try {
    const raw = storage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : null
  } catch {
    return null
  }
}

export function getImpersonation(): Impersonation | null {
  return read<Impersonation>(sessionStorage, IMPERSONATION_KEY)
}

export function setImpersonation(value: Impersonation): void {
  sessionStorage.setItem(IMPERSONATION_KEY, JSON.stringify(value))
}

export function clearImpersonation(): void {
  sessionStorage.removeItem(IMPERSONATION_KEY)
}

/** Token con el que se llama a la API: el de la suplantación, si la hay. */
export function getAuthToken(): string | null {
  return getImpersonation()?.token ?? localStorage.getItem(TOKEN_KEY)
}

export function setAuthToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token)
}

/** Cierra la sesión: la propia y la suplantación de esta pestaña. */
export function removeAuthToken(): void {
  clearImpersonation()
  localStorage.removeItem(TOKEN_KEY)
}
