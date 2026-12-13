import { beforeEach, describe, expect, it } from 'vitest'
import type { AxiosError } from 'axios'
import apiClient from '@/api/axios'
import { setImpersonation } from '@/utils/auth'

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
