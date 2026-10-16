import apiClient from './axios'
import type {
  PublicTrainingCenter,
  ManagedTrainingCenter,
  CreateTrainingCenterRequest,
} from '@/types'

export function getPublicCenters(): Promise<PublicTrainingCenter[]> {
  return apiClient.get<PublicTrainingCenter[]>('/training-centers/public').then((r) => r.data)
}

export function listCenters(): Promise<ManagedTrainingCenter[]> {
  return apiClient.get<ManagedTrainingCenter[]>('/training-centers').then((r) => r.data)
}

export function createCenter(dto: CreateTrainingCenterRequest): Promise<ManagedTrainingCenter> {
  return apiClient.post<ManagedTrainingCenter>('/training-centers', dto).then((r) => r.data)
}

export function updateCenter(
  id: string,
  dto: CreateTrainingCenterRequest
): Promise<ManagedTrainingCenter> {
  return apiClient.patch<ManagedTrainingCenter>(`/training-centers/${id}`, dto).then((r) => r.data)
}

export function deleteCenter(id: string): Promise<void> {
  return apiClient.delete(`/training-centers/${id}`).then(() => undefined)
}
