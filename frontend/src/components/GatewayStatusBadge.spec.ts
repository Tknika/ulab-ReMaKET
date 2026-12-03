import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import GatewayStatusBadge from '@/components/GatewayStatusBadge.vue'
import type { GatewayStatus } from '@/types'
import es from '@/i18n/locales/es.json'
import en from '@/i18n/locales/en.json'
import eu from '@/i18n/locales/eu.json'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

function render(status: Partial<GatewayStatus>) {
  const full: GatewayStatus = {
    id: 'g1',
    name: 'hex-01',
    connection: 'ONLINE',
    tunnel: 'UP',
    last_seen_at: '2030-01-01T09:45:00Z',
    tunnel_handshake_at: '2030-01-01T09:44:30Z',
    devices_up: 0,
    devices_total: 0,
    ...status,
  }
  return mount(GatewayStatusBadge, { props: { status: full }, global: { plugins: [i18n] } })
}

describe('GatewayStatusBadge', () => {
  it('en línea muestra también el estado del túnel con IsardVDI', () => {
    const badges = render({}).findAll('.badge')
    expect(badges.map((b) => b.text())).toEqual(['En línea', 'IsardVDI conectado'])
    expect(badges[0].classes()).toContain('badge--ok')
  })

  it('túnel caído en rojo', () => {
    const badges = render({ tunnel: 'DOWN' }).findAll('.badge')
    expect(badges[1].text()).toBe('IsardVDI caído')
    expect(badges[1].classes()).toContain('badge--danger')
  })

  it.each([
    ['OFFLINE', 'Sin conexión', 'badge--danger'],
    ['PENDING', 'Pendiente de alta', 'badge--neutral'],
  ] as const)('%s: sin estado de túnel, que no se conoce', (connection, text, cls) => {
    const badges = render({ connection, tunnel: 'UNKNOWN', last_seen_at: null }).findAll('.badge')
    expect(badges).toHaveLength(1)
    expect(badges[0].text()).toBe(text)
    expect(badges[0].classes()).toContain(cls)
  })

  it('las tres lenguas traducen todos los estados', () => {
    for (const messages of [es, en, eu]) {
      const g = messages.gateways
      for (const key of ['PENDING', 'ONLINE', 'OFFLINE'] as const) expect(g.connection[key]).toBeTruthy()
      for (const key of ['NOT_CONFIGURED', 'UP', 'DOWN', 'UNKNOWN'] as const)
        expect(g.tunnel_state[key]).toBeTruthy()
    }
  })
})
