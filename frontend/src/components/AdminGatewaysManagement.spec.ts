import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import AdminGatewaysManagement from '@/components/AdminGatewaysManagement.vue'
import type { Gateway, GatewayEnrollment } from '@/types'
import es from '@/i18n/locales/es.json'

vi.mock('@/api/gateways', () => ({
  listGateways: vi.fn(),
  createGateway: vi.fn(),
  updateGateway: vi.fn(),
  renewGatewayEnrollment: vi.fn(),
  deleteGateway: vi.fn(),
}))
vi.mock('@/api/trainingCenters', () => ({
  listCenters: vi.fn().mockResolvedValue([
    { id: 'c1', name: 'IMH' },
    { id: 'c2', name: 'Zubiri' },
  ]),
}))

import * as api from '@/api/gateways'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const gateway: Gateway = {
  id: 'g1',
  name: 'hex-01',
  connection: 'ONLINE',
  tunnel: 'UP',
  last_seen_at: '2030-01-01T09:45:00Z',
  tunnel_handshake_at: '2030-01-01T09:44:30Z',
  devices_up: 0,
  devices_total: 0,
  mockup_id: 'm1',
  mockup_name: 'PLC',
  training_center_id: 'c1',
  training_center_name: 'IMH',
  enrolled_at: '2030-01-01T09:00:00Z',
  enrollment_expires_at: null,
  serial: 'HGX123',
  model: 'E60iUGS',
  routeros_version: '7.25.2',
  agent_version: 1,
  agent_outdated: false,
  wan_address: '172.16.4.37/24',
  uptime_seconds: 90000,
  cpu_load: 2,
  free_memory: 1,
  tunnel_peers: 1,
  published_subnet: '10.3.0.0/24',
  vpn_configured: false,
  isard_synced: true,
  lan_interface: 'bridge',
  local_subnet: '192.168.88.0/24',
  router_ip: '192.168.88.1',
  config_state: 'APPLIED',
  config_applied_at: '2030-01-01T09:00:00Z',
  config_error: null,
  admin_password_custodied: true,
  admin_password_set_at: '2030-01-01T09:00:00Z',
  admin_password_revealed_at: null,
  admin_password_revealed_by: null,
  created_at: '2030-01-01T08:00:00Z',
}

const COMMAND = '/tool fetch url="https://remaket.example/api/gateways/enroll/abc" dst-path=remaket.rsc; /import remaket.rsc; /file remove remaket.rsc'

function render() {
  return mount(AdminGatewaysManagement, { global: { plugins: [i18n] }, attachTo: document.body })
}

describe('AdminGatewaysManagement', () => {
  beforeEach(() => {
    vi.mocked(api.listGateways).mockResolvedValue([gateway])
  })
  afterEach(() => {
    vi.clearAllMocks()
    document.body.innerHTML = ''
  })

  it('lista los gateways con su centro, maqueta, estado y equipo', async () => {
    const wrapper = render()
    await flushPromises()
    const row = wrapper.get('tbody tr').text()
    expect(row).toContain('hex-01')
    expect(row).toContain('IMH')
    expect(row).toContain('En «PLC»')
    expect(row).toContain('En línea')
    expect(row).toContain('E60iUGS · RouterOS 7.25.2')
    expect(row).toContain('encendido 1 d 1 h')
    expect(row).toContain('172.16.4.37/24')
    expect(row).toContain('VPN pendiente')
    expect(row).toContain('Configuración aplicada')
  })

  it('al crear un gateway muestra la orden de alta una sola vez', async () => {
    const created: GatewayEnrollment = {
      gateway: { ...gateway, id: 'g2', name: 'hex-02', connection: 'PENDING', mockup_id: null, mockup_name: null },
      command: COMMAND,
      expires_at: '2030-01-04T09:00:00Z',
    }
    vi.mocked(api.createGateway).mockResolvedValue(created)
    const wrapper = render()
    await flushPromises()

    await wrapper.get('button.button-primary').trigger('click')
    await flushPromises()
    const modal = document.body
    ;(modal.querySelector('#gw-name') as HTMLInputElement).value = 'hex-02'
    modal.querySelector('#gw-name')!.dispatchEvent(new Event('input'))
    // El admin elige centro, no maqueta.
    const options = [...modal.querySelectorAll('#gw-center option')].map((o) => o.textContent?.trim())
    expect(options).toEqual(['Sin centro', 'IMH', 'Zubiri'])
    expect(modal.querySelector('#gw-mockup')).toBeNull()
    const select = modal.querySelector('#gw-center') as HTMLSelectElement
    select.value = 'c2'
    select.dispatchEvent(new Event('change'))
    modal.querySelector('form')!.dispatchEvent(new Event('submit'))
    await flushPromises()

    expect(api.createGateway).toHaveBeenCalledWith({ name: 'hex-02', training_center_id: 'c2' })
    expect(document.body.querySelector('pre')?.textContent).toBe(COMMAND)
    expect(document.body.textContent).toContain('solo sirve una vez')
  })

  it('muestra el fallo al aplicar la configuración sin el prefijo de versión', async () => {
    vi.mocked(api.listGateways).mockResolvedValue([
      { ...gateway, config_state: 'FAILED', config_error: 'd267567adcb0e8f8: error al importarla' },
    ])
    const wrapper = render()
    await flushPromises()
    const row = wrapper.get('tbody tr').text()
    expect(row).toContain('Error al aplicar')
    expect(row).toContain('volvió a la anterior: error al importarla')
    expect(row).not.toContain('d267567adcb0e8f8')
  })

  it('no deja un temporizador si se sale durante la primera carga', async () => {
    let finish!: (v: never[]) => void
    vi.mocked(api.listGateways).mockReturnValue(new Promise((r) => (finish = r)))
    const spy = vi.spyOn(globalThis, 'setInterval')
    const wrapper = render()
    wrapper.unmount()
    finish([])
    await flushPromises()
    expect(spy.mock.calls.filter(([, ms]) => ms === 30_000)).toHaveLength(0)
    spy.mockRestore()
  })
})
