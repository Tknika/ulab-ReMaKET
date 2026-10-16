import apiClient from './axios'
import type {
  ReservationListItem,
  TeacherReservationListItem,
  CreateReservationRequest,
} from '@/types'

// ── Student ───────────────────────────────────────────────────

export function getMyReservations(): Promise<ReservationListItem[]> {
  return apiClient.get<ReservationListItem[]>('/reservations/me').then((r) => r.data)
}

export function createReservation(dto: CreateReservationRequest): Promise<ReservationListItem> {
  return apiClient.post<ReservationListItem>('/reservations', dto).then((r) => r.data)
}

export function cancelReservation(id: number): Promise<void> {
  return apiClient.delete(`/reservations/${id}`).then(() => undefined)
}

// ── Teacher ───────────────────────────────────────────────────

export function getTeacherReservations(params?: {
  mockup_id?: number
  slot_id?: number
}): Promise<TeacherReservationListItem[]> {
  return apiClient
    .get<TeacherReservationListItem[]>('/reservations/teacher', { params })
    .then((r) => r.data)
}

export function teacherCancelReservation(
  id: string,
  reason: string
): Promise<void> {
  return apiClient
    .patch(`/reservations/${id}/teacher-cancel`, { reason })
    .then(() => undefined)
}
