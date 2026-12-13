import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import type { AxiosError } from 'axios'
import apiClient from '@/api/axios'
import { getAuthToken, getImpersonation, setAuthToken, setImpersonation } from '@/utils/auth'

/** Pasa un error por los interceptores de respuesta del cliente. */
async function reject(status: number, detail: string): Promise<AxiosError<{ detail: string }>> {
  const error = { response: { status, data: { detail } } }
  const handlers = (apiClient.interceptors.response as any).handlers as { rejected: (e: unknown) => Promise<never> }[]
  return handlers[0].rejected(error).catch((e: AxiosError<{ detail: string }>) => e)
}

describe('apiClient: suplantación de solo lectura', () => {
  beforeEach(() => sessionStorage.clear())

  it('un 403 se explica en el idioma de la web', async () => {
    setImpersonation({ token: 't', expires_at: 'x', read_only: true, return_to: 'students' })
    const error = await reject(403, 'Solo lectura: …')
    expect(error.response?.data.detail).toContain('solo lectura')
  })

  it('sin solo lectura se deja el detalle de la API', async () => {
    setImpersonation({ token: 't', expires_at: 'x' })
    const error = await reject(403, 'No disponible mientras actúas como otro usuario')
    expect(error.response?.data.detail).toBe('No disponible mientras actúas como otro usuario')
  })
})


describe('apiClient: 401', () => {
  const location = window.location

  beforeEach(() => {
    sessionStorage.clear()
    localStorage.clear()
    // Para ver a dónde manda sin navegar de verdad.
    Object.defineProperty(window, 'location', { configurable: true, value: { pathname: '/es/admin/users', href: '' } })
  })
  afterEach(() => Object.defineProperty(window, 'location', { configurable: true, value: location }))

  async function reject401(token?: string): Promise<void> {
    const headers = token ? { Authorization: `Bearer ${token}` } : {}
    const handlers = (apiClient.interceptors.response as any).handlers as { rejected: (e: unknown) => Promise<never> }[]
    await handlers[0].rejected({ config: { headers }, response: { status: 401, data: {} } }).catch(() => undefined)
  }

  it('con el token de la sesión propia, la cierra', async () => {
    setAuthToken('propio')
    await reject401('propio')
    expect(getAuthToken()).toBeNull()
    expect(window.location.href).toBe('/es/login')
  })

  it('con el token suplantado, vuelve a la sesión propia sin cerrarla', async () => {
    setAuthToken('propio')
    setImpersonation({ token: 'suplantado', expires_at: 'x', return_to: 'admin/users' })
    await reject401('suplantado')
    expect(getImpersonation()).toBeNull()
    expect(getAuthToken()).toBe('propio')
  })

  it('con un token que ya no es el de la pestaña (p. ej. el suplantado tras volver), no hace nada', async () => {
    setAuthToken('propio')
    await reject401('suplantado')
    expect(getAuthToken()).toBe('propio')
    expect(window.location.href).toBe('')
  })
})
