import apiClient from './axios'
import type { LoginRequest, AuthResponse, ForgotPasswordRequest, ResetPasswordRequest } from '@/types'

export function login(dto: LoginRequest): Promise<AuthResponse> {
  return apiClient.post<AuthResponse>('/auth/login', dto).then((r) => r.data)
}

export function forgotPassword(dto: ForgotPasswordRequest): Promise<void> {
  return apiClient.post('/auth/forgot-password', dto).then(() => undefined)
}

export function resetPassword(dto: ResetPasswordRequest): Promise<void> {
  return apiClient.post('/auth/reset-password', dto).then(() => undefined)
}
