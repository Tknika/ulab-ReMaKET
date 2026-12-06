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
      impersonationExpiresAt.value = null
      user.value = null
    } finally {
      loading.value = false
    }
  }

  async function login(dto: LoginRequest): Promise<void> {
    const response = await apiLogin(dto)
    clearImpersonation()
    impersonationExpiresAt.value = null
    setAuthToken(response.access_token)
    user.value = response.user
  }

  /** Cierra la sesión propia y, si la hay, la suplantación. */
  function logout(): void {
    const impersonation = getImpersonation()
    // El token se borra antes de que salga la petición: se le pasa explícito.
    if (impersonation) void apiStopImpersonation(impersonation.token).catch(() => undefined)
    removeAuthToken()
    impersonationExpiresAt.value = null
    user.value = null
  }

  /** Empieza a actuar como otro usuario en esta pestaña (solo administración). */
  async function startImpersonation(userId: string): Promise<void> {
    const response = await apiImpersonate(userId)
    setImpersonation({ token: response.access_token, expires_at: response.expires_at })
    impersonationExpiresAt.value = response.expires_at
    user.value = response.user
  }

  /** Vuelve a la sesión propia. El fin se registra aunque la llamada falle. */
  async function stopImpersonation(): Promise<void> {
    try {
      await apiStopImpersonation()
    } catch {
      // Caducada o sin red: igualmente se descarta en esta pestaña.
    }
    clearImpersonation()
    impersonationExpiresAt.value = null
    user.value = null
    await fetchMe()
  }

  return {
    user: readonly(user),
    loading: readonly(loading),
    impersonationExpiresAt: readonly(impersonationExpiresAt),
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
