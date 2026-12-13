import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import AdminBackups from '@/components/AdminBackups.vue'
import type { BackupRun, BackupStatus } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

vi.mock('@/api/backups', () => ({ getBackupStatus: vi.fn() }))

import * as api from '@/api/backups'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const NOW = new Date('2030-01-02T12:00:00Z')

const ok: BackupRun = {
  id: 'r1',
  started_at: '2030-01-02T02:30:00Z',
  finished_at: '2030-01-02T02:34:05Z',
  succeeded: true,
  version: 'abcdef123456',
  host: 'remaket.example.org',
  repository: 's3:https://s3.example.org/remaket-backups',
  snapshot_id: '1a2b3c4d5e6f',
  total_bytes: 1_500_000_000,
  added_bytes: 2_400_000,
  snapshot_count: 12,
  keep_daily: 7,
  keep_weekly: 4,
  keep_monthly: 6,
  error: null,
}
const failed: BackupRun = {
  ...ok,
  id: 'r2',
  started_at: '2030-01-02T10:00:00Z',
  finished_at: '2030-01-02T10:00:30Z',
  succeeded: false,
  snapshot_id: null,
  total_bytes: null,
  added_bytes: null,
  snapshot_count: null,
  error: 'Fatal: unable to open repository',
}

function statusWith(runs: BackupRun[]): BackupStatus {
  return { max_age_hours: 26, last_success: runs.find((r) => r.succeeded) ?? null, runs }
}

let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(AdminBackups, { global: { plugins: [i18n, query.plugin] }, attachTo: document.body })
}

function summary(): string {
  return document.body.querySelector('[data-test="summary"]')?.textContent ?? ''
}

describe('AdminBackups', () => {
  afterEach(() => {
    vi.clearAllMocks()
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  it('muestra la última copia correcta, su retención y el historial', async () => {
    vi.useFakeTimers({ now: NOW, toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    vi.mocked(api.getBackupStatus).mockResolvedValue(statusWith([ok]))
    render()
    await flushPromises()
    expect(summary()).toContain('Al día')
    expect(summary()).toContain('s3:https://s3.example.org/remaket-backups')
    expect(summary()).toContain('7 diarias · 4 semanales · 6 mensuales')
    const row = document.body.querySelector('tbody tr')?.textContent ?? ''
    expect(row).toContain('Correcta')
    expect(row).toContain('4 min 5 s')
    expect(row).toContain('1,5 GB')
    expect(row).toContain('1a2b3c4d')
  })

  it('avisa si la última copia ha fallado y enseña su error', async () => {
    vi.useFakeTimers({ now: NOW, toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    vi.mocked(api.getBackupStatus).mockResolvedValue(statusWith([failed, ok]))
    render()
    await flushPromises()
    expect(summary()).toContain('Último intento fallido')
    const button = [...document.body.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Ver error')!
    button.click()
    await flushPromises()
    expect(document.body.querySelector('pre')?.textContent).toBe('Fatal: unable to open repository')
  })

  it('sin ninguna copia correcta, lo dice', async () => {
    vi.mocked(api.getBackupStatus).mockResolvedValue(statusWith([]))
    render()
    await flushPromises()
    expect(summary()).toContain('Sin copias')
    expect(document.body.textContent).toContain('Todavía no hay ninguna copia registrada.')
  })

  it('pasa a desactualizadas justo cuando la última correcta caduca, sin pedir nada más', async () => {
    vi.useFakeTimers({ now: NOW, toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    vi.mocked(api.getBackupStatus).mockResolvedValue(statusWith([ok]))
    render()
    await flushPromises()
    expect(summary()).toContain('Al día')
    // Caduca 26 h después de terminar: 02:34:05 + 26 h = 04:34:05 del día siguiente.
    vi.advanceTimersByTime(new Date('2030-01-03T04:34:00Z').getTime() - NOW.getTime())
    await flushPromises()
    expect(summary()).toContain('Al día')
    vi.advanceTimersByTime(7_000)
    await flushPromises()
    expect(summary()).toContain('Desactualizadas')
    expect(api.getBackupStatus).toHaveBeenCalledTimes(1)
  })

  it('una copia nueva llega como evento y se vuelve a pedir el estado', async () => {
    vi.mocked(api.getBackupStatus).mockResolvedValue(statusWith([]))
    render()
    await flushPromises()
    vi.mocked(api.getBackupStatus).mockResolvedValue(statusWith([ok]))
    await applyServerEvent(query.client, { type: 'backups.changed' })
    await flushPromises()
    expect(api.getBackupStatus).toHaveBeenCalledTimes(2)
    expect(document.body.querySelectorAll('tbody tr')).toHaveLength(1)
  })
})
