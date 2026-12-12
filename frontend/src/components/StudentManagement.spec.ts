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

import * as api from '@/api/users'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const student = (id: string, firstName: string) =>
  ({
    id,
    first_name: firstName,
    last_name: 'Ikaslea',
    email: `${id}@x.local`,
    role: 'STUDENT',
    locale: 'ES',
    is_active: true,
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
})
