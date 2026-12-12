import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import GatewayBackups from '@/components/GatewayBackups.vue'
import type { Gateway, GatewayBackup } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

vi.mock('@/api/gateways', () => ({
  listGatewayBackups: vi.fn(),
  getGatewayBackup: vi.fn(),
  getGatewayBackupDiff: vi.fn(),
  reviewGatewayBackup: vi.fn(),
  requestGatewayAction: vi.fn(),
}))

import * as api from '@/api/gateways'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

// Solo los campos que usa la ficha.
const gateway = {
  id: 'g1',
  name: 'hex-01',
  pending_action: null,
  backup_checked_at: '2030-01-01T10:00:00Z',
} as unknown as Gateway

const manual: GatewayBackup = {
  id: 'b2',
  created_at: '2030-01-01T10:00:00Z',
  routeros_version: '7.25.2',
  size: 2800,
  manual_change: true,
  changed_sections: ['/ip address'],
  reviewed_at: null,
  reviewed_by: null,
}
const first: GatewayBackup = { ...manual, id: 'b1', manual_change: false, changed_sections: null }

// Caché de datos nueva en cada montaje.
let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(GatewayBackups, { props: { gateway }, global: { plugins: [i18n, query.plugin] }, attachTo: document.body })
}

function button(text: string): HTMLButtonElement {
  return [...document.body.querySelectorAll('button')].find((b) => b.textContent?.trim() === text)!
}

describe('GatewayBackups', () => {
  beforeEach(() => {
    vi.mocked(api.listGatewayBackups).mockResolvedValue([manual, first])
  })
  afterEach(() => {
    vi.clearAllMocks()
    document.body.innerHTML = ''
  })

  it('lista las copias y destaca el cambio manual', async () => {
    render()
    await flushPromises()
    const items = [...document.body.querySelectorAll('li')].map((li) => li.textContent ?? '')
    expect(items).toHaveLength(2)
    expect(items[0]).toContain('Cambio manual')
    expect(items[0]).toContain('Cambia: /ip address')
    expect(items[1]).not.toContain('Cambio manual')
  })

  it('muestra los cambios respecto a la copia anterior', async () => {
    vi.mocked(api.getGatewayBackupDiff).mockResolvedValue('@@ -1 +1 @@\n-add address=192.168.0.254/24\n+add address=192.168.0.1/24')
    render()
    await flushPromises()
    button('Ver cambios').click()
    await flushPromises()
    expect(api.getGatewayBackupDiff).toHaveBeenCalledWith('g1', 'b2')
    expect(document.body.querySelector('pre')?.textContent).toContain('+add address=192.168.0.1/24')
  })

  it('da por revisado un cambio manual', async () => {
    vi.mocked(api.reviewGatewayBackup).mockResolvedValue({ ...manual, reviewed_at: '2030-01-01T11:00:00Z', reviewed_by: 'Ane Admin' })
    render()
    const invalidate = vi.spyOn(query.client, 'invalidateQueries')
    await flushPromises()
    button('Marcar como revisado').click()
    await flushPromises()
    expect(api.reviewGatewayBackup).toHaveBeenCalledWith('g1', 'b2')
    expect(document.body.textContent).toContain('Revisado por Ane Admin')
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['gateways'] })
  })

  it('pide una copia al gateway', async () => {
    render()
    await flushPromises()
    button('Hacer una copia ahora').click()
    await flushPromises()
    expect(api.requestGatewayAction).toHaveBeenCalledWith('g1', 'backup')
    expect(document.body.textContent).toContain('Copia pedida')
  })

  it('recarga las copias cuando el servidor avisa de un cambio en el gateway', async () => {
    render()
    await flushPromises()
    expect(api.listGatewayBackups).toHaveBeenCalledTimes(1)
    await applyServerEvent(query.client, { type: 'gateway.changed', gateway_id: 'g1' })
    await flushPromises()
    expect(api.listGatewayBackups).toHaveBeenCalledTimes(2)
  })
})
