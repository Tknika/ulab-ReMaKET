import { beforeEach, describe, expect, it, vi } from 'vitest'

const admin = { id: 'a1', first_name: 'Ada', last_name: 'Admin', role: 'ADMIN' }
const teacher = { id: 't1', first_name: 'Txema', last_name: 'Profe', role: 'TEACHER' }

const api = vi.hoisted(() => ({
  impersonate: vi.fn(),
  stopImpersonation: vi.fn(),
  getMe: vi.fn(),
}))

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  impersonate: api.impersonate,
  stopImpersonation: api.stopImpersonation,
}))
vi.mock('@/api/users', () => ({ getMe: api.getMe }))

import { useAuth } from '@/composables/useAuth'
import { getAuthToken, getImpersonation, setAuthToken } from '@/utils/auth'

describe('useAuth: suplantación', () => {
  beforeEach(() => {
    localStorage.clear()
    sessionStorage.clear()
    vi.clearAllMocks()
    setAuthToken('token-admin')
    useAuth().logout()
    setAuthToken('token-admin')
  })

  it('empieza a actuar como el usuario y conserva el token propio', async () => {
    api.impersonate.mockResolvedValue({
      access_token: 'token-profe',
      user: teacher,
      expires_at: '2026-12-06T10:00:00Z',
      read_only: false,
    })
    const auth = useAuth()

    await auth.startImpersonation('t1', 'admin/users')

    expect(api.impersonate).toHaveBeenCalledWith('t1')
    expect(auth.isImpersonating.value).toBe(true)
    expect(auth.user.value?.id).toBe('t1')
    expect(auth.impersonationExpiresAt.value).toBe('2026-12-06T10:00:00Z')
    expect(getAuthToken()).toBe('token-profe')
    expect(localStorage.getItem('remaket_token')).toBe('token-admin')
    expect(auth.impersonationReadOnly.value).toBe(false)
  })

  it('el profesorado suplanta en solo lectura y vuelve a «Mis alumnos»', async () => {
    const student = { id: 's1', first_name: 'Ane', last_name: 'Ikaslea', role: 'STUDENT' }
    api.impersonate.mockResolvedValue({ access_token: 'token-alumna', user: student, expires_at: 'x', read_only: true })
    api.stopImpersonation.mockResolvedValue(undefined)
    api.getMe.mockResolvedValue(teacher)
    const auth = useAuth()

    await auth.startImpersonation('s1', 'students')

    expect(auth.impersonationReadOnly.value).toBe(true)
    expect(getImpersonation()).toMatchObject({ read_only: true, return_to: 'students' })
    expect(await auth.stopImpersonation()).toBe('students')
    expect(auth.impersonationReadOnly.value).toBe(false)
  })

  it('vuelve a la sesión propia', async () => {
    api.impersonate.mockResolvedValue({ access_token: 'token-profe', user: teacher, expires_at: 'x' })
    api.stopImpersonation.mockResolvedValue(undefined)
    api.getMe.mockResolvedValue(admin)
    const auth = useAuth()
    await auth.startImpersonation('t1', 'admin/users')

    await auth.stopImpersonation()

    expect(api.stopImpersonation).toHaveBeenCalled()
    expect(auth.isImpersonating.value).toBe(false)
    expect(getAuthToken()).toBe('token-admin')
    expect(auth.user.value?.id).toBe('a1')
  })

  it('vuelve aunque falle el registro del fin', async () => {
    api.impersonate.mockResolvedValue({ access_token: 'token-profe', user: teacher, expires_at: 'x' })
    api.stopImpersonation.mockRejectedValue(new Error('sin red'))
    api.getMe.mockResolvedValue(admin)
    const auth = useAuth()
    await auth.startImpersonation('t1', 'admin/users')

    await auth.stopImpersonation()

    expect(auth.isImpersonating.value).toBe(false)
    expect(getAuthToken()).toBe('token-admin')
  })

  it('cerrar sesión durante la suplantación cierra ambas', async () => {
    api.impersonate.mockResolvedValue({ access_token: 'token-profe', user: teacher, expires_at: 'x' })
    api.stopImpersonation.mockResolvedValue(undefined)
    const auth = useAuth()
    await auth.startImpersonation('t1', 'admin/users')

    auth.logout()

    expect(api.stopImpersonation).toHaveBeenCalledWith('token-profe')
    expect(auth.isImpersonating.value).toBe(false)
    expect(getAuthToken()).toBeNull()
  })
})
