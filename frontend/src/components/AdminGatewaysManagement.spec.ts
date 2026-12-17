import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import AdminGatewaysManagement from '@/components/AdminGatewaysManagement.vue'
import type { Gateway, GatewayEnrollment } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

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
  tunnel_diagnosis: null,
  heartbeat_interval: null,
  heartbeat_interval_default: 60,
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
  admin_password_applied: true,
  admin_password_revealed_at: null,
  admin_password_revealed_by: null,
  pending_action: null,
  pending_action_at: null,
  pending_action_by: null,
  last_action: null,
  last_action_at: null,
  log_received_at: null,
  backup_checked_at: null,
  manual_change_at: null,
  created_at: '2030-01-01T08:00:00Z',
}

const COMMAND = '/tool fetch url="https://remaket.example/api/gateways/enroll/abc" dst-path=remaket.rsc; /import remaket.rsc; /file remove remaket.rsc'

// Caché de datos nueva en cada montaje.
let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(AdminGatewaysManagement, { global: { plugins: [i18n, query.plugin] }, attachTo: document.body })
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
    expect(row).toContain('E60iUGS · RouterOS 7.25.2')
    // La hora de arranque (última señal − tiempo encendido), que no cambia con cada heartbeat.
    expect(row).toContain('encendido desde 31/12/29, 9:45')
    expect(row).toContain('172.16.4.37/24')
  })

  it('muestra un solo estado, el más importante, con lo que hay que hacer', async () => {
    vi.mocked(api.listGateways).mockResolvedValue([
      { ...gateway, tunnel: 'NOT_CONFIGURED', manual_change_at: '2030-01-01T09:30:00Z' },
    ])
    const wrapper = render()
    await flushPromises()
    const cell = wrapper.findAll('tbody td')[2]
    // Sin la Remote VPN: un estado, no un chip por dato ("En línea", "Sin túnel", "VPN pendiente"…).
    expect(cell.findAll('.badge')).toHaveLength(0)
    expect(cell.text()).toContain('Falta conectar con IsardVDI')
    expect(cell.text()).not.toContain('En línea')
    // Llegan avisos: la última señal no aporta nada.
    expect(cell.text()).not.toContain('Última señal')
    // "Conectar" abre la ficha de IsardVDI; el aviso de cambio manual, las copias.
    expect(cell.get('button.link-button').text()).toBe('Conectar')
    expect(cell.get('button.warning-link').text()).toBe('Cambio manual sin revisar')
  })

  it('funcionando: el estado, nada más', async () => {
    vi.mocked(api.listGateways).mockResolvedValue([{ ...gateway, vpn_configured: true }])
    const wrapper = render()
    await flushPromises()
    const cell = wrapper.findAll('tbody td')[2]
    expect(cell.text()).toBe('Funcionando')
  })

  it('sin conexión: la hora de la última señal, y no desde cuándo está encendido', async () => {
    vi.mocked(api.listGateways).mockResolvedValue([{ ...gateway, connection: 'OFFLINE' }])
    const wrapper = render()
    await flushPromises()
    expect(wrapper.findAll('tbody td')[2].text()).toBe('Sin conexiónÚltima señal: 1/1/30, 10:45')
    expect(wrapper.get('tbody tr').text()).not.toContain('encendido')
  })

  it('sin túnel: la causa probable y, aparte, el diagnóstico con qué revisar', async () => {
    vi.mocked(api.listGateways).mockResolvedValue([
      {
        ...gateway,
        vpn_configured: true,
        tunnel: 'DOWN',
        tunnel_diagnosis: {
          cause: 'PORT_BLOCKED',
          endpoint: 'vdi.example.org:443',
          dns_ok: true,
          endpoint_ip: '203.0.113.5',
          ping_ok: true,
          last_up_at: null,
          last_up_wan: null,
          others_up: 2,
          others_down: 0,
          others_ping_ok: true,
        },
      },
    ])
    const wrapper = render()
    await flushPromises()
    const cell = wrapper.findAll('tbody td')[2]
    expect(cell.text()).toContain('Sin conexión con IsardVDI')
    expect(cell.get('[data-tunnel-cause]').text()).toBe('Llega a IsardVDI, pero no al puerto UDP 443')

    await cell.get('button.link-button').trigger('click')
    await flushPromises()
    const modal = document.body
    expect(modal.textContent).toContain('Otros gateways conectan con este mismo endpoint')
    const checks = [...modal.querySelectorAll('[data-check]')].map((li) => li.getAttribute('data-check'))
    expect(checks).toEqual(['udp', 'remote_vpn', 'same_network'])
    expect(modal.querySelector('[data-check="udp"]')?.textContent).toContain('vdi.example.org, puerto 443')
    const fact = (key: string) => modal.querySelector(`[data-fact="${key}"]`)?.textContent
    expect(fact('dns')).toBe('Sí, a 203.0.113.5')
    expect(fact('ping')).toBe('Sí')
    expect(fact('last_up')).toBe('Nunca con esta Remote VPN')
    expect(fact('others')).toBe('2 con conexión y 0 sin ella')
  })

  it('las acciones van en un menú, salvo editar', async () => {
    vi.mocked(api.renewGatewayEnrollment).mockResolvedValue({ gateway, command: COMMAND, expires_at: '2030-01-04T09:00:00Z' })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const wrapper = render()
    await flushPromises()
    expect(wrapper.findAll('tbody td:last-child button')).toHaveLength(2)

    await wrapper.get('button[aria-haspopup="menu"]').trigger('click')
    const items = [...document.body.querySelectorAll('[role="menuitem"]')].map((i) => i.textContent?.trim())
    expect(items).toEqual([
      'Conexión con IsardVDI', 'Acceso de administración', 'Acciones remotas', 'Copias de la configuración',
      'Nuevo código de alta', 'Eliminar',
    ])
    ;(document.body.querySelectorAll('[role="menuitem"]')[4] as HTMLButtonElement).click()
    await flushPromises()
    expect(api.renewGatewayEnrollment).toHaveBeenCalledWith('g1')
    expect(document.body.querySelector('[role="menu"]')).toBeNull()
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

    expect(api.createGateway).toHaveBeenCalledWith({ name: 'hex-02', training_center_id: 'c2', heartbeat_interval: null })
    expect(document.body.querySelector('pre')?.textContent).toBe(COMMAND)
    expect(document.body.textContent).toContain('solo sirve una vez')
  })

  it('el intervalo de heartbeat va en opciones avanzadas al editar', async () => {
    vi.mocked(api.updateGateway).mockResolvedValue({ ...gateway, heartbeat_interval: 300 })
    const wrapper = render()
    await flushPromises()
    await wrapper.get('button[title="Editar gateway"]').trigger('click')
    await flushPromises()

    const details = document.body.querySelector('details') as HTMLDetailsElement
    // Plegado mientras el gateway use el valor predeterminado.
    expect(details.open).toBe(false)
    expect(details.querySelector('summary')?.textContent).toBe('Opciones avanzadas')
    const select = details.querySelector('#gw-heartbeat') as HTMLSelectElement
    expect([...select.options].map((o) => o.textContent?.trim())).toEqual([
      'Predeterminado (1 minuto)', '30 segundos', '1 minuto', '2 minutos', '5 minutos',
    ])
    select.selectedIndex = 4
    select.dispatchEvent(new Event('change'))
    document.body.querySelector('form')!.dispatchEvent(new Event('submit'))
    await flushPromises()

    expect(api.updateGateway).toHaveBeenCalledWith('g1', {
      name: 'hex-01', training_center_id: 'c1', heartbeat_interval: 300,
    })
  })

  it('las opciones avanzadas se abren si el gateway tiene un intervalo propio', async () => {
    vi.mocked(api.listGateways).mockResolvedValue([{ ...gateway, heartbeat_interval: 120 }])
    const wrapper = render()
    await flushPromises()
    await wrapper.get('button[title="Editar gateway"]').trigger('click')
    await flushPromises()
    expect((document.body.querySelector('details') as HTMLDetailsElement).open).toBe(true)
    expect((document.body.querySelector('#gw-heartbeat') as HTMLSelectElement).selectedIndex).toBe(3)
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

  it('se actualiza sola cuando el servidor avisa de un cambio en un gateway', async () => {
    const wrapper = render()
    await flushPromises()
    expect(wrapper.get('tbody tr').text()).toContain('hex-01')

    vi.mocked(api.listGateways).mockResolvedValue([{ ...gateway, name: 'hex-02' }])
    await applyServerEvent(query.client, { type: 'gateway.changed', gateway_id: 'g1' })
    await flushPromises()
    expect(api.listGateways).toHaveBeenCalledTimes(2)
    expect(wrapper.get('tbody tr').text()).toContain('hex-02')
  })
})
