import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import GatewayIsardSetup from '@/components/GatewayIsardSetup.vue'
import type { GatewayIsardSetup as Setup } from '@/types'
import es from '@/i18n/locales/es.json'

vi.mock('@/api/gateways', () => ({
  getGatewayIsardSetup: vi.fn(),
  uploadGatewayVpnConf: vi.fn(),
  removeGatewayVpnConf: vi.fn(),
}))

import * as api from '@/api/gateways'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const PENDING: Setup = {
  gateway_id: 'g1',
  gateway_name: 'hex-01',
  vpn_name: 'remaket-hex-01',
  published_subnet: '10.3.0.0/24',
  isard_group_name: 'Gateway hex-01',
  isard_group_ready: true,
  isard_synced: true,
  vpn_configured: false,
  vpn_address: null,
  vpn_endpoint: null,
  vpn_configured_at: null,
}

function render() {
  return mount(GatewayIsardSetup, {
    props: { gatewayId: 'g1', gatewayName: 'hex-01' },
    global: { plugins: [i18n] },
    attachTo: document.body,
  })
}

describe('GatewayIsardSetup', () => {
  afterEach(() => {
    vi.clearAllMocks()
    document.body.innerHTML = ''
  })

  it('sin VPN muestra los datos exactos para el admin de IsardVDI', async () => {
    vi.mocked(api.getGatewayIsardSetup).mockResolvedValue(PENDING)
    render()
    await flushPromises()
    const text = document.body.textContent ?? ''
    expect(text).toContain('VPN pendiente')
    expect(text).toContain('remaket-hex-01')
    expect(text).toContain('10.3.0.0/24')
    expect(text).toContain('Gateway hex-01')
    expect(text).not.toContain('aún no ha creado este grupo')
  })

  it('avisa si el worker todavía no ha creado el grupo', async () => {
    vi.mocked(api.getGatewayIsardSetup).mockResolvedValue({ ...PENDING, isard_group_ready: false })
    render()
    await flushPromises()
    expect(document.body.textContent).toContain('aún no ha creado este grupo')
  })

  it('sube el .conf pegado y avisa del cambio', async () => {
    vi.mocked(api.getGatewayIsardSetup).mockResolvedValue(PENDING)
    vi.mocked(api.uploadGatewayVpnConf).mockResolvedValue({
      ...PENDING,
      vpn_configured: true,
      vpn_address: '10.0.0.9',
      vpn_endpoint: 'vdi.example.org:443',
      vpn_configured_at: '2030-01-01T09:00:00Z',
    })
    const wrapper = render()
    await flushPromises()
    const textarea = document.body.querySelector('textarea')!
    textarea.value = '[Interface]\nAddress = 10.0.0.9'
    textarea.dispatchEvent(new Event('input'))
    await flushPromises()
    const save = [...document.body.querySelectorAll('button')].find((b) => b.textContent?.includes('Guardar .conf'))!
    save.click()
    await flushPromises()

    expect(api.uploadGatewayVpnConf).toHaveBeenCalledWith('g1', '[Interface]\nAddress = 10.0.0.9')
    expect(wrapper.emitted('changed')).toHaveLength(1)
    expect(document.body.textContent).toContain('VPN configurada')
    expect(document.body.textContent).toContain('10.0.0.9')
    expect(document.body.querySelector('textarea')).toBeNull()
  })
})
