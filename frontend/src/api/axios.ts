import axios from 'axios'
import { clearImpersonation, getAuthToken, getImpersonation, removeAuthToken } from '@/utils/auth'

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

/**
 * La API ha rechazado el token (401). Con suplantación, se vuelve a la sesión
 * propia, que sigue guardada, en vez de cerrarla; si no, se cierra la sesión.
 * Recarga la página: así no queda nada del usuario anterior en memoria.
 */
export function handleUnauthorized(): void {
  const locale = window.location.pathname.split('/')[1]
  if (getImpersonation()) {
    clearImpersonation()
    window.location.href = `/${locale}/admin/users`
  } else {
    removeAuthToken()
    window.location.href = `/${locale}/login`
  }
}

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) handleUnauthorized()
    return Promise.reject(error)
  }
)

export default apiClient
