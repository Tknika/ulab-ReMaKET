import type { GatewayConfigState, GatewayConnection, GatewayTunnel } from '@/types'

/**
 * Estado único de un gateway: de todo lo que se sabe de él, lo más importante.
 * Así la lista muestra un solo estado por gateway en vez de un chip por dato.
 */
export type GatewayHealth =
  | 'PENDING' // sin dar de alta
  | 'OFFLINE' // no da señal
  | 'CONFIG_FAILED' // la última configuración falló (volvió a la anterior)
  | 'CONFIG_UNAVAILABLE' // ReMaKET no puede generarla
  | 'TUNNEL_DOWN' // túnel con IsardVDI caído
  | 'CONFIG_PENDING' // aplicando una configuración nueva
  | 'NO_VPN' // falta conectarlo con IsardVDI (subir su Remote VPN)
  | 'OK' // funcionando y conectado con IsardVDI
  | 'ONLINE' // en línea, sin datos del túnel

export type HealthLevel = 'ok' | 'warn' | 'danger' | 'neutral'

export const HEALTH_LEVEL: Record<GatewayHealth, HealthLevel> = {
  PENDING: 'neutral',
  OFFLINE: 'danger',
  CONFIG_FAILED: 'danger',
  CONFIG_UNAVAILABLE: 'danger',
  TUNNEL_DOWN: 'danger',
  CONFIG_PENDING: 'warn',
  NO_VPN: 'warn',
  OK: 'ok',
  ONLINE: 'ok',
}

export interface HealthInput {
  connection: GatewayConnection
  tunnel: GatewayTunnel
  // Solo los ve la administración.
  config_state?: GatewayConfigState
  vpn_configured?: boolean
}

export function gatewayHealth(g: HealthInput): GatewayHealth {
  if (g.connection === 'PENDING') return 'PENDING'
  if (g.connection === 'OFFLINE') return 'OFFLINE'
  if (g.config_state === 'FAILED') return 'CONFIG_FAILED'
  if (g.config_state === 'UNAVAILABLE') return 'CONFIG_UNAVAILABLE'
  if (g.tunnel === 'DOWN') return 'TUNNEL_DOWN'
  if (g.config_state === 'PENDING') return 'CONFIG_PENDING'
  if (g.vpn_configured === false || g.tunnel === 'NOT_CONFIGURED') return 'NO_VPN'
  return g.tunnel === 'UP' ? 'OK' : 'ONLINE'
}

/** Host y puerto de un endpoint WireGuard (``host:puerto``, con corchetes si es IPv6). */
export function endpointParts(endpoint: string | null | undefined): { host: string; port: string } {
  if (!endpoint) return { host: '—', port: '—' }
  const i = endpoint.lastIndexOf(':')
  if (i <= 0 || endpoint.endsWith(']')) return { host: endpoint, port: '—' }
  return { host: endpoint.slice(0, i).replace(/^\[|\]$/g, ''), port: endpoint.slice(i + 1) }
}
