import apiClient from './axios'
import type {
  PublicMockupListItem,
  PublicMockupDetail,
  ManagedMockupSummary,
  ManagedMockupDetail,
  ManagedMockupInput,
  AdminMockupSummary,
  AdminStatistics,
  AvailabilitySlotResponse,
  CreateAvailabilitySlotRequest,
  BatchAvailabilityRequest,
  CancelSlotRequest,
  BulkCancelSlotsRequest,
  TeacherResource,
  IsardTemplate,
} from '@/types'

// ── Public ────────────────────────────────────────────────────

export function getPublicMockups(): Promise<PublicMockupListItem[]> {
  return apiClient.get<PublicMockupListItem[]>('/mockups/public').then((r) => r.data)
}

export function getPublicMockup(slug: string): Promise<PublicMockupDetail> {
  return apiClient.get<PublicMockupDetail>(`/mockups/public/${slug}`).then((r) => r.data)
}

export function getTeachingResources(slug: string): Promise<TeacherResource[]> {
  return apiClient.get<TeacherResource[]>(`/mockups/teacher/${slug}/teaching-resources`).then((r) => r.data)
}

// ── Admin ─────────────────────────────────────────────────────

export function adminListMockups(): Promise<AdminMockupSummary[]> {
  return apiClient.get<AdminMockupSummary[]>('/mockups/admin').then((r) => r.data)
}

export function adminGetStatistics(params?: {
  mockup_id?: number
  teacher_id?: number
  center_id?: number
  from_date?: string
  to_date?: string
}): Promise<AdminStatistics> {
  return apiClient
    .get<AdminStatistics>('/mockups/admin/statistics', { params })
    .then((r) => r.data)
}

// ── Managed (teacher) ────────────────────────────────────────

export function listManagedMockups(): Promise<ManagedMockupSummary[]> {
  return apiClient.get<ManagedMockupSummary[]>('/mockups/manage').then((r) => r.data)
}

export function getManagedMockup(id: string): Promise<ManagedMockupDetail> {
  return apiClient.get<ManagedMockupDetail>(`/mockups/manage/${id}`).then((r) => r.data)
}

export function createMockup(dto: ManagedMockupInput): Promise<ManagedMockupDetail> {
  return apiClient.post<ManagedMockupDetail>('/mockups/manage', dto).then((r) => r.data)
}

export function updateMockup(id: string, dto: ManagedMockupInput): Promise<ManagedMockupDetail> {
  return apiClient.patch<ManagedMockupDetail>(`/mockups/manage/${id}`, dto).then((r) => r.data)
}

export function deleteMockup(id: string): Promise<void> {
  return apiClient.delete(`/mockups/manage/${id}`).then(() => undefined)
}

export function listIsardTemplates(): Promise<IsardTemplate[]> {
  return apiClient.get<IsardTemplate[]>('/mockups/manage/isard-templates').then((r) => r.data)
}

// ── Slots ─────────────────────────────────────────────────────

export function createSlot(
  mockupId: string,
  dto: CreateAvailabilitySlotRequest
): Promise<AvailabilitySlotResponse> {
  return apiClient
    .post<AvailabilitySlotResponse>(`/mockups/manage/${mockupId}/slots`, dto)
    .then((r) => r.data)
}

export function batchCreateSlots(
  mockupId: string,
  dto: BatchAvailabilityRequest
): Promise<AvailabilitySlotResponse[]> {
  return apiClient
    .post<AvailabilitySlotResponse[]>(`/mockups/manage/${mockupId}/slots/batch`, dto)
    .then((r) => r.data)
}

export function cancelSlot(
  mockupId: string,
  slotId: string,
  dto: CancelSlotRequest
): Promise<AvailabilitySlotResponse> {
  return apiClient
    .patch<AvailabilitySlotResponse>(`/mockups/manage/${mockupId}/slots/${slotId}/cancel`, dto)
    .then((r) => r.data)
}

export function bulkCancelSlots(
  mockupId: string,
  dto: BulkCancelSlotsRequest
): Promise<AvailabilitySlotResponse[]> {
  return apiClient
    .patch<AvailabilitySlotResponse[]>(`/mockups/manage/${mockupId}/slots/bulk-cancel`, dto)
    .then((r) => r.data)
}
