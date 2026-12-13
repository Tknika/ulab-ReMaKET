import { beforeEach, describe, expect, it } from 'vitest'
import {
  clearImpersonation,
  getAuthToken,
  getImpersonation,
  impersonationReturnPath,
  removeAuthToken,
  setAuthToken,
  setImpersonation,
} from '@/utils/auth'

describe('tokens de sesión', () => {
  beforeEach(() => {
    localStorage.clear()
    sessionStorage.clear()
  })

  it('sin suplantación usa el token propio', () => {
    setAuthToken('propio')
    expect(getAuthToken()).toBe('propio')
    expect(getImpersonation()).toBeNull()
  })

  it('la suplantación de la pestaña sustituye al token propio sin borrarlo', () => {
    setAuthToken('propio')
    setImpersonation({ token: 'suplantado', expires_at: '2026-12-06T10:00:00Z' })
    expect(getAuthToken()).toBe('suplantado')

    clearImpersonation()
    expect(getAuthToken()).toBe('propio')
  })

  it('cerrar sesión borra ambos', () => {
    setAuthToken('propio')
    setImpersonation({ token: 'suplantado', expires_at: '2026-12-06T10:00:00Z' })
    removeAuthToken()
    expect(getAuthToken()).toBeNull()
    expect(getImpersonation()).toBeNull()
  })

  it('ignora una suplantación guardada corrupta', () => {
    setAuthToken('propio')
    sessionStorage.setItem('remaket_impersonation', '{no es json')
    expect(getAuthToken()).toBe('propio')
  })

  it('al terminar se vuelve a la pantalla desde la que se suplantó', () => {
    const base = { token: 't', expires_at: 'x' }
    expect(impersonationReturnPath('eu', { ...base, return_to: 'students' })).toBe('/eu/students')
    // Suplantaciones guardadas antes de que existiera return_to: las de la administración.
    expect(impersonationReturnPath('es', base)).toBe('/es/admin/users')
  })
})
