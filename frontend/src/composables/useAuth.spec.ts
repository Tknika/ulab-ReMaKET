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
import { getAuthToken, setAuthToken } from '@/utils/auth'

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
    })
    const auth = useAuth()

    await auth.startImpersonation('t1')

    expect(api.impersonate).toHaveBeenCalledWith('t1')
    expect(auth.isImpersonating.value).toBe(true)
    expect(auth.user.value?.id).toBe('t1')
    expect(auth.impersonationExpiresAt.value).toBe('2026-12-06T10:00:00Z')
    expect(getAuthToken()).toBe('token-profe')
    expect(localStorage.getItem('remaket_token')).toBe('token-admin')
  })

  it('vuelve a la sesión propia', async () => {
    api.impersonate.mockResolvedValue({ access_token: 'token-profe', user: teacher, expires_at: 'x' })
    api.stopImpersonation.mockResolvedValue(undefined)
    api.getMe.mockResolvedValue(admin)
    const auth = useAuth()
    await auth.startImpersonation('t1')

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
    await auth.startImpersonation('t1')

    await auth.stopImpersonation()

    expect(auth.isImpersonating.value).toBe(false)
    expect(getAuthToken()).toBe('token-admin')
  })

  it('cerrar sesión durante la suplantación cierra ambas', async () => {
    api.impersonate.mockResolvedValue({ access_token: 'token-profe', user: teacher, expires_at: 'x' })
    api.stopImpersonation.mockResolvedValue(undefined)
    const auth = useAuth()
    await auth.startImpersonation('t1')

    auth.logout()

    expect(api.stopImpersonation).toHaveBeenCalledWith('token-profe')
    expect(auth.isImpersonating.value).toBe(false)
    expect(getAuthToken()).toBeNull()
  })
})
