import apiClient from './axios'
import type {
  CenterGateway,
  Gateway,
  GatewayAction,
  GatewayAdminPassword,
  GatewayBackup,
  GatewayEnrollment,
  GatewayInput,
  GatewayIsardSetup,
  GatewayLog,
} from '@/types'

export function listGateways(): Promise<Gateway[]> {
  return apiClient.get<Gateway[]>('/gateways').then((r) => r.data)
}

/** Crea el gateway y devuelve su código de alta (solo se muestra una vez). */
export function createGateway(dto: GatewayInput): Promise<GatewayEnrollment> {
  return apiClient.post<GatewayEnrollment>('/gateways', dto).then((r) => r.data)
}

export function updateGateway(id: string, dto: GatewayInput): Promise<Gateway> {
  return apiClient.patch<Gateway>(`/gateways/${id}`, dto).then((r) => r.data)
}

/** Genera un código de alta nuevo para repetir el alta del gateway. */
export function renewGatewayEnrollment(id: string): Promise<GatewayEnrollment> {
  return apiClient.post<GatewayEnrollment>(`/gateways/${id}/enrollment`).then((r) => r.data)
}

export function deleteGateway(id: string): Promise<void> {
  return apiClient.delete(`/gateways/${id}`).then(() => undefined)
}

// ── Profesorado: gateways del centro ──────────────────────────────────────────

export function listCenterGateways(): Promise<CenterGateway[]> {
  return apiClient.get<CenterGateway[]>('/gateways/center').then((r) => r.data)
}

/** Asigna el gateway a una maqueta del centro, o lo deja libre con `null`. */
export function assignCenterGateway(id: string, mockupId: string | null): Promise<CenterGateway> {
  return apiClient
    .put<CenterGateway>(`/gateways/center/${id}/mockup`, { mockup_id: mockupId })
    .then((r) => r.data)
}

// ── Administración: conexión con IsardVDI ─────────────────────────────────────

export function getGatewayIsardSetup(id: string): Promise<GatewayIsardSetup> {
  return apiClient.get<GatewayIsardSetup>(`/gateways/${id}/isard`).then((r) => r.data)
}

/** Sube el .conf de la Remote VPN creada en IsardVDI (se guarda cifrado). */
export function uploadGatewayVpnConf(id: string, conf: string): Promise<GatewayIsardSetup> {
  return apiClient.put<GatewayIsardSetup>(`/gateways/${id}/isard/vpn`, { conf }).then((r) => r.data)
}

export function removeGatewayVpnConf(id: string): Promise<GatewayIsardSetup> {
  return apiClient.delete<GatewayIsardSetup>(`/gateways/${id}/isard/vpn`).then((r) => r.data)
}

// ── Administración: contraseña de admin del gateway ───────────────────────────

/** Muestra la contraseña custodiada (la consulta queda registrada). */
export function revealGatewayAdminPassword(id: string): Promise<GatewayAdminPassword> {
  return apiClient.post<GatewayAdminPassword>(`/gateways/${id}/admin-password`).then((r) => r.data)
}

/** Genera otra contraseña; el gateway la aplica con su siguiente configuración. */
export function rotateGatewayAdminPassword(id: string): Promise<Gateway> {
  return apiClient.post<Gateway>(`/gateways/${id}/admin-password/rotate`).then((r) => r.data)
}

// ── Administración: acciones remotas ──────────────────────────────────────────

/** Pide una acción; el gateway la recibe en su siguiente heartbeat. */
export function requestGatewayAction(id: string, action: GatewayAction): Promise<Gateway> {
  return apiClient.post<Gateway>(`/gateways/${id}/action`, { action }).then((r) => r.data)
}

export function cancelGatewayAction(id: string): Promise<Gateway> {
  return apiClient.delete<Gateway>(`/gateways/${id}/action`).then((r) => r.data)
}

/** Últimas líneas del registro que envió el gateway (se piden con `send-log`). */
export function getGatewayLog(id: string): Promise<GatewayLog> {
  return apiClient.get<GatewayLog>(`/gateways/${id}/log`).then((r) => r.data)
}

// ── Administración: copias de la configuración ────────────────────────────────

export function listGatewayBackups(id: string): Promise<GatewayBackup[]> {
  return apiClient.get<GatewayBackup[]>(`/gateways/${id}/backups`).then((r) => r.data)
}

/** Contenido de una copia (el `/export` del gateway, sin los scripts de ReMaKET). */
export function getGatewayBackup(id: string, backupId: string): Promise<string> {
  return apiClient
    .get<string>(`/gateways/${id}/backups/${backupId}`, { responseType: 'text' })
    .then((r) => r.data)
}

/** Cambios respecto a la copia anterior (diff unificado; vacío si es la primera). */
export function getGatewayBackupDiff(id: string, backupId: string): Promise<string> {
  return apiClient
    .get<string>(`/gateways/${id}/backups/${backupId}/diff`, { responseType: 'text' })
    .then((r) => r.data)
}

export function reviewGatewayBackup(id: string, backupId: string): Promise<GatewayBackup> {
  return apiClient.post<GatewayBackup>(`/gateways/${id}/backups/${backupId}/reviewed`).then((r) => r.data)
}
