import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import AdminImpersonations from '@/components/AdminImpersonations.vue'
import type { ImpersonationPage, ImpersonationSession } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

vi.mock('@/api/impersonations', () => ({ listImpersonations: vi.fn(), listImpersonationRequests: vi.fn() }))

import * as api from '@/api/impersonations'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const NOW = new Date('2030-01-02T12:00:00Z')

const active: ImpersonationSession = {
  id: 's2',
  actor_id: 't1',
  actor_email: 'profe@remaket.local',
  actor_role: 'TEACHER',
  user_id: 'u1',
  user_email: 'alumno@remaket.local',
  user_role: 'STUDENT',
  read_only: true,
  started_at: '2030-01-02T11:30:00Z',
  expires_at: '2030-01-02T12:30:00Z',
  ended_at: null,
  request_count: 0,
  last_request_at: null,
}
const ended: ImpersonationSession = {
  ...active,
  id: 's1',
  actor_id: 'a1',
  actor_email: 'admin@remaket.local',
  actor_role: 'ADMIN',
  user_email: 'profe@remaket.local',
  user_role: 'TEACHER',
  read_only: false,
  started_at: '2030-01-02T09:00:00Z',
  expires_at: '2030-01-02T10:00:00Z',
  ended_at: '2030-01-02T09:20:00Z',
  request_count: 2,
  last_request_at: '2030-01-02T09:10:00Z',
}

function pageOf(items: ImpersonationSession[], total = items.length, offset = 0): ImpersonationPage {
  return { items, total, limit: 50, offset, retention_days: 365 }
}

let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(AdminImpersonations, { global: { plugins: [i18n, query.plugin] }, attachTo: document.body })
}

function rows(): string[] {
  return [...document.body.querySelectorAll('[data-test="session"]')].map((r) => r.textContent ?? '')
}

function button(text: string): HTMLButtonElement {
  return [...document.body.querySelectorAll('button')].find((b) => b.textContent?.trim() === text)!
}

describe('AdminImpersonations', () => {
  afterEach(() => {
    vi.clearAllMocks()
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  it('muestra quién, como quién, el alcance, el estado y la retención', async () => {
    vi.useFakeTimers({ now: NOW, toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    vi.mocked(api.listImpersonations).mockResolvedValue(pageOf([active, ended]))
    render()
    await flushPromises()
    expect(document.body.textContent).toContain('Se conserva 365 días')
    const [first, second] = rows()
    expect(first).toContain('profe@remaket.local')
    expect(first).toContain('alumno@remaket.local')
    expect(first).toContain('Solo lectura')
    expect(first).toContain('En curso')
    expect(second).toContain('Acceso completo')
    expect(second).toContain('Terminada')
    expect(api.listImpersonations).toHaveBeenCalledWith({ limit: 50, offset: 0 })
  })

  it('sin suplantaciones, lo dice', async () => {
    vi.mocked(api.listImpersonations).mockResolvedValue(pageOf([]))
    render()
    await flushPromises()
    expect(document.body.querySelector('[data-test="empty"]')?.textContent).toContain('Nadie ha actuado')
  })

  it('filtra al pulsar Filtrar, no con cada tecla', async () => {
    vi.mocked(api.listImpersonations).mockResolvedValue(pageOf([ended]))
    const wrapper = render()
    await flushPromises()
    await wrapper.find('input[type="search"]').setValue('  admin@ ')
    await wrapper.find('input[type="date"]').setValue('2030-01-01')
    expect(api.listImpersonations).toHaveBeenCalledTimes(1)
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(api.listImpersonations).toHaveBeenLastCalledWith({
      limit: 50,
      offset: 0,
      q: 'admin@',
      date_from: '2030-01-01',
    })
  })

  it('pagina de 50 en 50', async () => {
    vi.mocked(api.listImpersonations).mockResolvedValue(pageOf([ended], 120))
    render()
    await flushPromises()
    expect(document.body.querySelector('[data-test="pager"]')?.textContent).toContain('1–1 de 120')
    button('Siguiente').click()
    await flushPromises()
    expect(api.listImpersonations).toHaveBeenLastCalledWith({ limit: 50, offset: 50 })
  })

  it('enseña las peticiones de una suplantación', async () => {
    vi.mocked(api.listImpersonations).mockResolvedValue(pageOf([ended]))
    vi.mocked(api.listImpersonationRequests).mockResolvedValue([
      { at: '2030-01-02T09:05:00Z', method: 'GET', path: '/users/me' },
      { at: '2030-01-02T09:10:00Z', method: 'DELETE', path: '/auth/impersonate' },
    ])
    render()
    await flushPromises()
    button('Ver').click()
    await flushPromises()
    expect(api.listImpersonationRequests).toHaveBeenCalledWith('s1')
    const list = document.body.querySelector('[data-test="requests"]')?.textContent ?? ''
    expect(list).toContain('/users/me')
    expect(list).toContain('DELETE')
  })

  it('pasa a caducada a la hora de caducar, sin pedir nada más', async () => {
    vi.useFakeTimers({ now: NOW, toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    vi.mocked(api.listImpersonations).mockResolvedValue(pageOf([active]))
    render()
    await flushPromises()
    expect(rows()[0]).toContain('En curso')
    vi.advanceTimersByTime(31 * 60_000)
    await flushPromises()
    expect(rows()[0]).toContain('caducó')
    expect(api.listImpersonations).toHaveBeenCalledTimes(1)
  })

  it('una suplantación nueva llega como evento y se vuelve a pedir la lista', async () => {
    vi.mocked(api.listImpersonations).mockResolvedValue(pageOf([]))
    render()
    await flushPromises()
    vi.mocked(api.listImpersonations).mockResolvedValue(pageOf([active]))
    await applyServerEvent(query.client, { type: 'impersonations.changed' })
    await flushPromises()
    expect(api.listImpersonations).toHaveBeenCalledTimes(2)
    expect(rows()).toHaveLength(1)
  })
})
