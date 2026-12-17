import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import GatewayStatusBadge from '@/components/GatewayStatusBadge.vue'
import { type GatewayHealth, type HealthInput, gatewayHealth } from '@/utils/gatewayHealth'
import es from '@/i18n/locales/es.json'
import en from '@/i18n/locales/en.json'
import eu from '@/i18n/locales/eu.json'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const OK: HealthInput = { connection: 'ONLINE', tunnel: 'UP', config_state: 'APPLIED', vpn_configured: true }

describe('gatewayHealth', () => {
  it.each([
    [{}, 'OK'],
    [{ connection: 'PENDING', tunnel: 'UNKNOWN' }, 'PENDING'],
    // Sin conexión, lo demás no se conoce o está desfasado.
    [{ connection: 'OFFLINE', tunnel: 'UNKNOWN', config_state: 'FAILED' }, 'OFFLINE'],
    [{ config_state: 'FAILED', tunnel: 'DOWN' }, 'CONFIG_FAILED'],
    [{ config_state: 'UNAVAILABLE' }, 'CONFIG_UNAVAILABLE'],
    [{ tunnel: 'DOWN', config_state: 'PENDING' }, 'TUNNEL_DOWN'],
    // Con la Remote VPN recién subida, el túnel llega con la configuración que se está aplicando.
    [{ config_state: 'PENDING', tunnel: 'NOT_CONFIGURED' }, 'CONFIG_PENDING'],
    [{ vpn_configured: false, tunnel: 'NOT_CONFIGURED' }, 'NO_VPN'],
    [{ tunnel: 'UNKNOWN' }, 'ONLINE'],
  ] as [Partial<HealthInput>, GatewayHealth][])('%o → %s', (overrides, expected) => {
    expect(gatewayHealth({ ...OK, ...overrides })).toBe(expected)
  })

  it('el profesorado, sin datos de la configuración, ve conexión y túnel', () => {
    expect(gatewayHealth({ connection: 'ONLINE', tunnel: 'NOT_CONFIGURED' })).toBe('NO_VPN')
    expect(gatewayHealth({ connection: 'ONLINE', tunnel: 'UP' })).toBe('OK')
  })
})

describe('GatewayStatusBadge', () => {
  function render(status: Partial<HealthInput>) {
    return mount(GatewayStatusBadge, { props: { status: { ...OK, ...status } }, global: { plugins: [i18n] } })
  }

  it('muestra un solo estado, el más importante', () => {
    const wrapper = render({ vpn_configured: false, tunnel: 'NOT_CONFIGURED' })
    expect(wrapper.text()).toBe('Falta conectar con IsardVDI')
    expect(wrapper.findAll('.badge')).toHaveLength(0)
  })

  it('funcionando', () => {
    expect(render({}).text()).toBe('Funcionando')
  })

  it('el túnel caído habla de la conexión, no de IsardVDI, y no se confunde con «Sin conexión»', () => {
    expect(render({ tunnel: 'DOWN' }).text()).toBe('Sin conexión con IsardVDI')
    const labels = Object.values(es.gateways.health)
    expect(new Set(labels).size).toBe(labels.length)
  })

  it('las tres lenguas traducen todos los estados y las causas del túnel caído', () => {
    const causes = ['DNS', 'ISARD_VPN', 'UNREACHABLE', 'NETWORK_CHANGED', 'PORT_BLOCKED', 'NEVER_CONNECTED', 'LOST'] as const
    for (const messages of [es, en, eu]) {
      for (const cause of causes) {
        expect(messages.gateways.tunnel.cause[cause]).toBeTruthy()
        expect(messages.gateways.tunnel.explain[cause]).toBeTruthy()
      }
    }
  })

  it('las tres lenguas traducen todos los estados', () => {
    const all: GatewayHealth[] = [
      'PENDING', 'OFFLINE', 'CONFIG_FAILED', 'CONFIG_UNAVAILABLE', 'TUNNEL_DOWN',
      'CONFIG_PENDING', 'NO_VPN', 'OK', 'ONLINE',
    ]
    for (const messages of [es, en, eu]) {
      for (const key of all) expect(messages.gateways.health[key]).toBeTruthy()
    }
  })
})
