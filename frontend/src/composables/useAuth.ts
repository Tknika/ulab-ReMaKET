import { ref, computed, readonly } from 'vue'
import { getMe } from '@/api/users'
import { login as apiLogin } from '@/api/auth'
import { getAuthToken, setAuthToken, removeAuthToken } from '@/utils/auth'
import type { AuthUser, LoginRequest } from '@/types'

const user = ref<AuthUser | null>(null)
const loading = ref(false)

export function useAuth() {
  const isAuthenticated = computed(() => user.value !== null)
  const isAdmin = computed(() => user.value?.role === 'ADMIN')
  const isTeacher = computed(() => user.value?.role === 'TEACHER')
  const isStudent = computed(() => user.value?.role === 'STUDENT')

  async function fetchMe(): Promise<void> {
    if (!getAuthToken()) return
    loading.value = true
    try {
      user.value = await getMe()
    } catch {
      removeAuthToken()
      user.value = null
    } finally {
      loading.value = false
    }
  }

  async function login(dto: LoginRequest): Promise<void> {
    const response = await apiLogin(dto)
    setAuthToken(response.access_token)
    user.value = response.user
  }

  function logout(): void {
    removeAuthToken()
    user.value = null
  }

  return {
    user: readonly(user),
    loading: readonly(loading),
    isAuthenticated,
    isAdmin,
    isTeacher,
    isStudent,
    fetchMe,
    login,
    logout,
  }
}
