import apiClient from './axios'
import type {
  LoginRequest,
  AuthResponse,
  ForgotPasswordRequest,
  ResetPasswordRequest,
  ImpersonationResponse,
} from '@/types'

export function login(dto: LoginRequest): Promise<AuthResponse> {
  return apiClient.post<AuthResponse>('/auth/login', dto).then((r) => r.data)
}

export function forgotPassword(dto: ForgotPasswordRequest): Promise<void> {
  return apiClient.post('/auth/forgot-password', dto).then(() => undefined)
}

export function resetPassword(dto: ResetPasswordRequest): Promise<void> {
  return apiClient.post('/auth/reset-password', dto).then(() => undefined)
}

// ── Suplantación (solo administración) ───────────────────────

export function impersonate(userId: string): Promise<ImpersonationResponse> {
  return apiClient
    .post<ImpersonationResponse>(`/auth/impersonate/${encodeURIComponent(userId)}`)
    .then((r) => r.data)
}

/**
 * Registra el fin de la suplantación y revoca su token; se llama con el token suplantado.
 * `token` lo fija explícitamente para cuando ya se ha borrado (al cerrar sesión).
 */
export function stopImpersonation(token?: string): Promise<void> {
  const headers = token ? { Authorization: `Bearer ${token}` } : undefined
  return apiClient.delete('/auth/impersonate', { headers }).then(() => undefined)
}
