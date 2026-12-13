import apiClient from './axios'
import type { BackupStatus } from '@/types'

/** Estado de las copias de seguridad del servidor (solo lectura: las hace el servidor). */
export function getBackupStatus(): Promise<BackupStatus> {
  return apiClient.get<BackupStatus>('/backups').then((r) => r.data)
}
