import axios from 'axios'
import { i18n } from '@/i18n'
import {
  clearImpersonation,
  getAuthToken,
  getImpersonation,
  impersonationReturnPath,
  removeAuthToken,
} from '@/utils/auth'

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? 'http://localhost:4004',
  headers: { 'Content-Type': 'application/json' },
})

apiClient.interceptors.request.use((config) => {
  const token = getAuthToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

/** Token con el que salió una petición (cabecera `Authorization`), si llevaba. */
function bearerOf(headers: unknown): string | undefined {
  const value = (headers as Record<string, unknown> | undefined)?.Authorization
  return typeof value === 'string' && value.startsWith('Bearer ') ? value.slice(7) : undefined
}

/**
 * La API ha rechazado el token (401). Con suplantación, se vuelve a la sesión
 * propia, que sigue guardada, en vez de cerrarla; si no, se cierra la sesión.
 * Recarga la página: así no queda nada del usuario anterior en memoria.
 *
 * Con `token` (el que se rechazó), no hace nada si la pestaña ya usa otro: es
 * una petición que salió antes de cambiar de sesión. P. ej., al «Volver a mi
 * sesión» el token suplantado se revoca, y una petición que aún iba con él no
 * debe cerrar la sesión propia.
 */
export function handleUnauthorized(token?: string): void {
  if (token !== undefined && token !== getAuthToken()) return
  const locale = window.location.pathname.split('/')[1]
  const impersonation = getImpersonation()
  if (impersonation) {
    clearImpersonation()
    window.location.href = impersonationReturnPath(locale, impersonation)
  } else {
    removeAuthToken()
    window.location.href = `/${locale}/login`
  }
}

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) handleUnauthorized(bearerOf(error.config?.headers))
    else if (error.response?.status === 403 && getImpersonation()?.read_only && error.response.data) {
      // Suplantación de solo lectura: la API rechaza todo cambio. Se muestra en
      // el idioma de la web en vez del detalle de la API.
      error.response.data.detail = i18n.global.t('impersonation.read_only_blocked')
    }
    return Promise.reject(error)
  }
)

export default apiClient
