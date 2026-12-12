import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import AdminUsersManagement from '@/components/AdminUsersManagement.vue'
import type { LinkedAccountSummary, ManagedUser } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

vi.mock('@/api/users', () => ({
  listManagedUsers: vi.fn(),
  createManagedUser: vi.fn(),
  updateManagedUser: vi.fn(),
  deleteManagedUser: vi.fn(),
}))
vi.mock('@/api/trainingCenters', () => ({ listCenters: vi.fn().mockResolvedValue([]) }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('@/composables/useAuth', () => ({ useAuth: () => ({ startImpersonation: vi.fn() }) }))
vi.mock('@/composables/useLocale', async () => {
  const { ref } = await import('vue')
  return { useLocale: () => ({ currentLocale: ref('es') }) }
})

import * as api from '@/api/users'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const user = (id: string, firstName: string, isActive = true, linkedAccounts: LinkedAccountSummary[] = []) =>
  ({
    id,
    first_name: firstName,
    last_name: 'Demo',
    email: `${id}@x.local`,
    role: 'TEACHER',
    locale: 'ES',
    is_active: isActive,
    must_change_password: false,
    training_center_id: null,
    training_center_name: null,
    created_at: '2030-01-01T00:00:00Z',
    linked_accounts: linkedAccounts,
  }) as ManagedUser

let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(AdminUsersManagement, { global: { plugins: [i18n, query.plugin] } })
}

describe('AdminUsersManagement', () => {
  beforeEach(() => vi.mocked(api.listManagedUsers).mockResolvedValue([user('u1', 'Ane')]))
  afterEach(() => vi.clearAllMocks())

  it('se actualiza sola cuando cambia un usuario', async () => {
    const wrapper = render()
    await flushPromises()
    expect(wrapper.text()).toContain('Ane')
    expect(wrapper.text()).toContain('Activo')

    vi.mocked(api.listManagedUsers).mockResolvedValue([user('u1', 'Ane', false)])
    await applyServerEvent(query.client, { type: 'user.changed', user_id: 'u1' })
    await flushPromises()
    expect(wrapper.text()).toContain('Inactivo')
  })

  it('muestra el estado de la cuenta de IsardVDI y lo sigue', async () => {
    const isard = (status: LinkedAccountSummary['status'], syncing = false, lastError: string | null = null) => [
      { provider: 'isard', status, syncing, last_error: lastError },
    ]
    vi.mocked(api.listManagedUsers).mockResolvedValue([
      user('u1', 'Ane', true, isard('NEEDS_PASSWORD', true)),
      { ...user('u2', 'Iker'), role: 'STUDENT' },
    ])
    const wrapper = render()
    await flushPromises()
    const cells = () => wrapper.findAll('tbody tr').map((row) => row.findAll('td')[5])
    // Solo el nombre, con el color del estado; el estado va en el título.
    const badge = () => cells()[0].get('.badge')
    expect(cells()[0].text()).toBe('IsardVDI')
    expect(badge().classes()).toContain('badge--warn')
    expect(badge().attributes('title')).toBe('IsardVDI: Sincronizando…')
    expect(cells()[1].text()).toBe('—')

    // El worker no puede aplicar la contraseña: se ve el error al pasar el ratón.
    vi.mocked(api.listManagedUsers).mockResolvedValue([user('u1', 'Ane', true, isard('ERROR', false, 'rechazada'))])
    await applyServerEvent(query.client, { type: 'linked_account.changed', provider: 'isard' })
    await flushPromises()
    expect(badge().classes()).toContain('badge--danger')
    expect(badge().attributes('title')).toBe('IsardVDI: Error (rechazada)')
    expect(badge().attributes('aria-label')).toBe('IsardVDI: Error (rechazada)')
  })
})
