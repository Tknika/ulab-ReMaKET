import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import GatewayRemoteActions from '@/components/GatewayRemoteActions.vue'
import type { Gateway } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

vi.mock('@/api/gateways', () => ({
  requestGatewayAction: vi.fn(),
  cancelGatewayAction: vi.fn(),
  getGatewayLog: vi.fn(),
}))

import * as api from '@/api/gateways'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

// Solo los campos que usa la ficha.
const gateway = {
  id: 'g1',
  name: 'hex-01',
  config_state: 'APPLIED',
  pending_action: null,
  pending_action_at: null,
  pending_action_by: null,
  last_action: null,
  last_action_at: null,
  log_received_at: null,
} as unknown as Gateway

// Caché de datos nueva en cada montaje.
let query = createTestQuery()

function render(overrides: Partial<Gateway> = {}) {
  query = createTestQuery()
  return mount(GatewayRemoteActions, {
    props: { gateway: { ...gateway, ...overrides } },
    global: { plugins: [i18n, query.plugin] },
    attachTo: document.body,
  })
}

function buttons(): string[] {
  return [...document.body.querySelectorAll('li button')].map((b) => b.textContent?.trim() ?? '')
}

describe('GatewayRemoteActions', () => {
  beforeEach(() => {
    vi.mocked(api.getGatewayLog).mockResolvedValue({ received_at: null, lines: [] })
  })
  afterEach(() => {
    vi.clearAllMocks()
    vi.restoreAllMocks()
    document.body.innerHTML = ''
  })

  it('solo ofrece reintentar la configuración si ha fallado', async () => {
    render()
    await flushPromises()
    expect(buttons()).toEqual(['Reiniciar el gateway', 'Pedir el registro'])
    document.body.innerHTML = ''
    render({ config_state: 'FAILED' })
    await flushPromises()
    expect(buttons()).toContain('Reintentar la configuración')
  })

  it('pide confirmación antes de reiniciar', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    render()
    const invalidate = vi.spyOn(query.client, 'invalidateQueries')
    await flushPromises()
    ;(document.body.querySelector('li button') as HTMLButtonElement).click()
    await flushPromises()
    expect(confirm).toHaveBeenCalled()
    expect(api.requestGatewayAction).not.toHaveBeenCalled()

    confirm.mockReturnValue(true)
    ;(document.body.querySelector('li button') as HTMLButtonElement).click()
    await flushPromises()
    expect(api.requestGatewayAction).toHaveBeenCalledWith('g1', 'reboot')
    // El listado de gateways se recarga con la acción pendiente.
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['gateways'] })
  })

  it('muestra la acción pendiente y permite anularla', async () => {
    render({ pending_action: 'send-log', pending_action_by: 'Ane Admin', pending_action_at: '2030-01-01T09:00:00Z' })
    await flushPromises()
    expect(document.body.textContent).toContain('Pendiente: Pedir el registro. La pidió Ane Admin')
    const cancel = [...document.body.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Anular')!
    cancel.click()
    await flushPromises()
    expect(api.cancelGatewayAction).toHaveBeenCalledWith('g1')
  })

  it('muestra el registro que envió el gateway', async () => {
    vi.mocked(api.getGatewayLog).mockResolvedValue({
      received_at: '2030-01-01T09:00:00Z',
      lines: [
        { time: '2030-01-01 10:00:00', topics: ['script', 'error'], message: 'remaket: configuracion no aplicada' },
      ],
    })
    render({ log_received_at: '2030-01-01T09:00:00Z' })
    await flushPromises()
    expect(document.body.querySelector('pre')?.textContent).toContain(
      '2030-01-01 10:00:00  script,error  remaket: configuracion no aplicada',
    )
  })

  it('recarga el registro cuando el servidor avisa de un cambio en el gateway', async () => {
    render()
    await flushPromises()
    expect(api.getGatewayLog).toHaveBeenCalledTimes(1)
    await applyServerEvent(query.client, { type: 'gateway.changed', gateway_id: 'g1' })
    await flushPromises()
    expect(api.getGatewayLog).toHaveBeenCalledTimes(2)
    // Los de otro gateway no le afectan.
    await applyServerEvent(query.client, { type: 'gateway.changed', gateway_id: 'g2' })
    await flushPromises()
    expect(api.getGatewayLog).toHaveBeenCalledTimes(2)
  })
})
