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

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const locale = window.location.pathname.split('/')[1]
      if (getImpersonation()) {
        // La suplantación ha caducado (o ya no vale): se vuelve a la sesión
        // propia, que sigue guardada, en vez de cerrarla.
        clearImpersonation()
        window.location.href = `/${locale}/admin/users`
      } else {
        removeAuthToken()
        window.location.href = `/${locale}/login`
      }
    }
    return Promise.reject(error)
  }
)

export default apiClient
