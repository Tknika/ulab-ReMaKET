import apiClient from './axios'
import { resolveAppFileUrl } from '@/utils/files'

/**
 * Upload an image (JPEG/PNG/WebP/SVG) or PDF to S3 storage via the backend.
 * Returns the public URL of the uploaded file.
 */
export async function uploadFile(file: File): Promise<string> {
  const formData = new FormData()
  formData.append('file', file)
  const response = await apiClient.post<{ url: string }>('/files/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return resolveAppFileUrl(response.data.url) ?? response.data.url
}
