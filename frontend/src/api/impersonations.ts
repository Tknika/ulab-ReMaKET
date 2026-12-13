import apiClient from './axios'
import type { ImpersonationFilters, ImpersonationPage, ImpersonationRequest } from '@/types'

/** Historial de suplantaciones, de la más reciente a la más antigua (administración). */
export function listImpersonations(filters: ImpersonationFilters): Promise<ImpersonationPage> {
  return apiClient.get<ImpersonationPage>('/admin/impersonations', { params: filters }).then((r) => r.data)
}

/** Peticiones hechas durante una suplantación. */
export function listImpersonationRequests(id: string): Promise<ImpersonationRequest[]> {
  return apiClient
    .get<ImpersonationRequest[]>(`/admin/impersonations/${encodeURIComponent(id)}/requests`)
    .then((r) => r.data)
}
