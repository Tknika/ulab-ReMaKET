/**
 * Utilidades IPv4 para la red local de las maquetas.
 *
 * Las máquinas de IsardVDI ven cada equipo de la maqueta en la subred
 * publicada del gateway, en la misma posición que en la subred local (NAT 1:1).
 */

function toInt(ip: string): number | null {
  const parts = ip.trim().split('.')
  if (parts.length !== 4) return null
  let value = 0
  for (const part of parts) {
    if (!/^\d{1,3}$/.test(part) || Number(part) > 255) return null
    value = value * 256 + Number(part)
  }
  return value
}

function fromInt(value: number): string {
  return [24, 16, 8, 0].map((shift) => Math.floor(value / 2 ** shift) % 256).join('.')
}

function parseSubnet(cidr: string): { base: number; size: number } | null {
  const [ip, bits] = cidr.trim().split('/')
  const base = toInt(ip ?? '')
  const prefix = Number(bits)
  if (base === null || !Number.isInteger(prefix) || prefix < 0 || prefix > 32) return null
  return { base, size: 2 ** (32 - prefix) }
}

/** IP con la que se ve `ip` desde IsardVDI, o null si no se puede calcular. */
export function publishedIp(ip: string, localSubnet: string, publishedSubnet: string | null): string | null {
  if (!publishedSubnet) return null
  const local = parseSubnet(localSubnet)
  const published = parseSubnet(publishedSubnet)
  const address = toInt(ip)
  if (!local || !published || address === null || local.size !== published.size) return null
  const offset = address - local.base
  if (offset < 0 || offset >= local.size) return null
  return fromInt(published.base + offset)
}
