import apiClient from './axios'
import type {
  AuthUser,
  UpdateProfileRequest,
  ChangePasswordRequest,
  ForceChangePasswordRequest,
  ManagedUser,
  CreateManagedUserRequest,
  ManagedUserAdminRequest,
  UpdateManagedUserRequest,
  ChangeUserPasswordRequest,
  ImportStudentsCsvResult,
  LinkedAccount,
  SyncLinkedAccountRequest,
} from '@/types'

// ── Current user ──────────────────────────────────────────────

export function getMe(): Promise<AuthUser> {
  return apiClient.get<AuthUser>('/users/me').then((r) => r.data)
}

export function updateProfile(dto: UpdateProfileRequest): Promise<AuthUser> {
  return apiClient.patch<AuthUser>('/users/me', dto).then((r) => r.data)
}

export function changePassword(dto: ChangePasswordRequest): Promise<void> {
  return apiClient.post('/users/me/password', dto).then(() => undefined)
}

export function forceChangePassword(dto: ForceChangePasswordRequest): Promise<void> {
  return apiClient.post('/users/me/force-change-password', dto).then(() => undefined)
}

// ── Cuentas vinculadas ────────────────────────────────────────

export function listMyLinkedAccounts(): Promise<LinkedAccount[]> {
  return apiClient.get<LinkedAccount[]>('/users/me/linked-accounts').then((r) => r.data)
}

export function syncLinkedAccount(provider: string, dto: SyncLinkedAccountRequest): Promise<void> {
  return apiClient.post(`/users/me/linked-accounts/${encodeURIComponent(provider)}/sync`, dto).then(() => undefined)
}

// ── All managed users – unified CRUD (ADMIN only) ────────────

export function listManagedUsers(): Promise<ManagedUser[]> {
  return apiClient.get<ManagedUser[]>('/users/manage').then((r) => r.data)
}

export function createManagedUser(dto: ManagedUserAdminRequest): Promise<ManagedUser> {
  return apiClient.post<ManagedUser>('/users/manage', dto).then((r) => r.data)
}

export function updateManagedUser(id: string, dto: UpdateManagedUserRequest): Promise<ManagedUser> {
  return apiClient.patch<ManagedUser>(`/users/manage/${id}`, dto).then((r) => r.data)
}

export function deleteManagedUser(id: string): Promise<void> {
  return apiClient.delete(`/users/manage/${id}`).then(() => undefined)
}

// ── Students managed by teacher ──────────────────────────────

export function listMyStudents(): Promise<ManagedUser[]> {
  return apiClient.get<ManagedUser[]>('/users/students').then((r) => r.data)
}

export function createStudent(dto: CreateManagedUserRequest): Promise<ManagedUser> {
  return apiClient.post<ManagedUser>('/users/students', dto).then((r) => r.data)
}

export function updateStudent(id: string, dto: UpdateManagedUserRequest): Promise<ManagedUser> {
  return apiClient.patch<ManagedUser>(`/users/students/${id}`, dto).then((r) => r.data)
}

export function changeStudentPassword(id: string, dto: ChangeUserPasswordRequest): Promise<void> {
  return apiClient.patch(`/users/students/${id}/password`, dto).then(() => undefined)
}

export function deleteStudent(id: string): Promise<void> {
  return apiClient.delete(`/users/students/${id}`).then(() => undefined)
}

export function importStudentsCsv(csv: string): Promise<ImportStudentsCsvResult> {
  return apiClient
    .post<ImportStudentsCsvResult>('/users/students/import-csv', { csv_content: csv })
    .then((r) => r.data)
}
