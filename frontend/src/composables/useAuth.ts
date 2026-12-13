import { ref, computed, readonly } from 'vue'
import { getMe } from '@/api/users'
import {
  login as apiLogin,
  impersonate as apiImpersonate,
  stopImpersonation as apiStopImpersonation,
} from '@/api/auth'
import {
  getAuthToken,
  setAuthToken,
  removeAuthToken,
  getImpersonation,
  setImpersonation,
  clearImpersonation,
} from '@/utils/auth'
import type { AuthUser, LoginRequest } from '@/types'

const user = ref<AuthUser | null>(null)
const loading = ref(false)
/** Caducidad de la suplantación de esta pestaña, o null si no se suplanta. */
const impersonationExpiresAt = ref<string | null>(getImpersonation()?.expires_at ?? null)
/** La suplantación de esta pestaña es de solo lectura (la del profesorado). */
const impersonationReadOnly = ref<boolean>(getImpersonation()?.read_only ?? false)
/**
 * Token con el que esta pestaña llama a la API (el de la suplantación, si la
 * hay). Cambia al iniciar o cerrar sesión y al empezar o terminar de suplantar:
 * con él se reinician el stream de eventos y la caché de datos.
 */
const token = ref<string | null>(getAuthToken())

function syncToken(): void {
  token.value = getAuthToken()
}

export function useAuth() {
  const isAuthenticated = computed(() => user.value !== null)
  const isAdmin = computed(() => user.value?.role === 'ADMIN')
  const isTeacher = computed(() => user.value?.role === 'TEACHER')
  const isStudent = computed(() => user.value?.role === 'STUDENT')
  const isImpersonating = computed(() => impersonationExpiresAt.value !== null)

  async function fetchMe(): Promise<void> {
    if (!getAuthToken()) return
    loading.value = true
    try {
      user.value = await getMe()
    } catch {
      removeAuthToken()
      syncToken()
      impersonationExpiresAt.value = null
      impersonationReadOnly.value = false
      user.value = null
    } finally {
      loading.value = false
    }
  }

  async function login(dto: LoginRequest): Promise<void> {
    const response = await apiLogin(dto)
    clearImpersonation()
    impersonationExpiresAt.value = null
    impersonationReadOnly.value = false
    setAuthToken(response.access_token)
    syncToken()
    user.value = response.user
  }

  /** Cierra la sesión propia y, si la hay, la suplantación. */
  function logout(): void {
    const impersonation = getImpersonation()
    // El token se borra antes de que salga la petición: se le pasa explícito.
    if (impersonation) void apiStopImpersonation(impersonation.token).catch(() => undefined)
    removeAuthToken()
    syncToken()
    impersonationExpiresAt.value = null
    impersonationReadOnly.value = false
    user.value = null
  }

  /**
   * Empieza a actuar como otro usuario en esta pestaña: la administración, con
   * cualquiera que no sea administrador; el profesorado, con sus alumnos y en
   * solo lectura. ``returnTo`` es la ruta (sin el idioma) a la que se vuelve.
   */
  async function startImpersonation(userId: string, returnTo: string): Promise<void> {
    const response = await apiImpersonate(userId)
    setImpersonation({
      token: response.access_token,
      expires_at: response.expires_at,
      read_only: response.read_only,
      return_to: returnTo,
    })
    syncToken()
    impersonationExpiresAt.value = response.expires_at
    impersonationReadOnly.value = response.read_only
    user.value = response.user
  }

  /**
   * Vuelve a la sesión propia. El fin se registra aunque la llamada falle.
   * Devuelve la ruta (sin el idioma) desde la que se empezó a suplantar.
   */
  async function stopImpersonation(): Promise<string | undefined> {
    const returnTo = getImpersonation()?.return_to
    try {
      await apiStopImpersonation()
    } catch {
      // Caducada o sin red: igualmente se descarta en esta pestaña.
    }
    clearImpersonation()
    syncToken()
    impersonationExpiresAt.value = null
    impersonationReadOnly.value = false
    user.value = null
    await fetchMe()
    return returnTo
  }

  return {
    user: readonly(user),
    loading: readonly(loading),
    impersonationExpiresAt: readonly(impersonationExpiresAt),
    impersonationReadOnly: readonly(impersonationReadOnly),
    token: readonly(token),
    isAuthenticated,
    isAdmin,
    isTeacher,
    isStudent,
    isImpersonating,
    fetchMe,
    login,
    logout,
    startImpersonation,
    stopImpersonation,
  }
}
