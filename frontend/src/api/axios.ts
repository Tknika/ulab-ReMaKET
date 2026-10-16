import axios from 'axios'
import { getAuthToken, removeAuthToken } from '@/utils/auth'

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
      removeAuthToken()
      window.location.href = `/${window.location.pathname.split('/')[1]}/login`
    }
    return Promise.reject(error)
  }
)

export default apiClient
