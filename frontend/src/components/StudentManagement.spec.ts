import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import StudentManagement from '@/components/StudentManagement.vue'
import type { ManagedUser } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

vi.mock('@/api/users', () => ({
  listMyStudents: vi.fn(),
  createStudent: vi.fn(),
  updateStudent: vi.fn(),
  deleteStudent: vi.fn(),
  changeStudentPassword: vi.fn(),
  importStudentsCsv: vi.fn(),
}))

const startImpersonation = vi.hoisted(() => vi.fn())
const push = vi.hoisted(() => vi.fn())
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
vi.mock('@/composables/useAuth', () => ({ useAuth: () => ({ startImpersonation }) }))
vi.mock('@/composables/useLocale', async () => {
  const { ref } = await import('vue')
  return { useLocale: () => ({ currentLocale: ref('es') }) }
})

import * as api from '@/api/users'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const student = (id: string, firstName: string, isActive = true) =>
  ({
    id,
    first_name: firstName,
    last_name: 'Ikaslea',
    email: `${id}@x.local`,
    role: 'STUDENT',
    locale: 'ES',
    is_active: isActive,
    must_change_password: false,
    training_center_id: 'c1',
    training_center_name: 'Centro',
    created_at: '2030-01-01T00:00:00Z',
  }) as ManagedUser

let query = createTestQuery()

describe('StudentManagement', () => {
  beforeEach(() => vi.mocked(api.listMyStudents).mockResolvedValue([student('s1', 'Ane')]))
  afterEach(() => vi.clearAllMocks())

  it('muestra el alumnado que da de alta otra persona del centro', async () => {
    query = createTestQuery()
    const wrapper = mount(StudentManagement, { global: { plugins: [i18n, query.plugin] } })
    await flushPromises()
    expect(wrapper.text()).toContain('Ane')

    vi.mocked(api.listMyStudents).mockResolvedValue([student('s1', 'Ane'), student('s2', 'Jon')])
    await applyServerEvent(query.client, { type: 'user.changed', user_id: 's2' })
    await flushPromises()
    expect(wrapper.text()).toContain('Jon')
  })

  it('«Ver como este alumno» entra en su sesión y vuelve a «Mis alumnos»', async () => {
    vi.mocked(api.listMyStudents).mockResolvedValue([student('s1', 'Ane'), student('s2', 'Jon', false)])
    startImpersonation.mockResolvedValue(undefined)
    query = createTestQuery()
    const wrapper = mount(StudentManagement, { global: { plugins: [i18n, query.plugin] } })
    await flushPromises()

    const buttons = wrapper.findAll('button[aria-label^="Ver como este alumno"]')
    // Solo el alumnado activo: a un alumno desactivado no se le puede suplantar.
    expect(buttons).toHaveLength(1)
    await buttons[0].trigger('click')
    await flushPromises()

    expect(startImpersonation).toHaveBeenCalledWith('s1', 'students')
    expect(push).toHaveBeenCalledWith('/es/dashboard')
  })

  it('muestra el error si la API no deja suplantar', async () => {
    startImpersonation.mockRejectedValue({ response: { data: { detail: 'El alumno no es de tu centro' } } })
    query = createTestQuery()
    const wrapper = mount(StudentManagement, { global: { plugins: [i18n, query.plugin] } })
    await flushPromises()

    await wrapper.find('button[aria-label^="Ver como este alumno"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('El alumno no es de tu centro')
    expect(push).not.toHaveBeenCalled()
  })
})
