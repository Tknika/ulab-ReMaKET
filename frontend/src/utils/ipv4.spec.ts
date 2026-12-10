import { describe, expect, it } from 'vitest'
import { publishedIp } from '@/utils/ipv4'

describe('publishedIp', () => {
  it('traduce a la misma posición en la subred publicada', () => {
    expect(publishedIp('192.168.0.10', '192.168.0.0/24', '10.3.5.0/24')).toBe('10.3.5.10')
    expect(publishedIp('192.168.0.254', '192.168.0.0/24', '10.3.5.0/24')).toBe('10.3.5.254')
  })

  it.each([
    ['192.168.1.10', '192.168.0.0/24', '10.3.5.0/24'], // fuera de la subred local
    ['192.168.0.10', '192.168.0.0/24', null], // sin gateway
    ['192.168.0.10', '192.168.0.0/23', '10.3.5.0/24'], // tamaños distintos
    ['no-es-ip', '192.168.0.0/24', '10.3.5.0/24'],
    ['192.168.0.300', '192.168.0.0/24', '10.3.5.0/24'],
  ])('%s en %s → %s: no se puede calcular', (ip, local, published) => {
    expect(publishedIp(ip, local, published)).toBeNull()
  })
})
