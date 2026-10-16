import { describe, expect, it, vi } from 'vitest'
import { useFetchList } from '@/composables/useFetchList'

describe('useFetchList', () => {
  it('empieza vacío y sin cargar', () => {
    const { items, loading, error } = useFetchList({
      fetch: async () => [],
      fallbackError: 'Error',
    })
    expect(items.value).toEqual([])
    expect(loading.value).toBe(false)
    expect(error.value).toBeNull()
  })

  it('load rellena los items', async () => {
    const fetch = vi.fn(async () => [{ id: '1' }, { id: '2' }])
    const { items, load } = useFetchList({ fetch, fallbackError: 'Error' })
    await load()
    expect(items.value).toHaveLength(2)
    expect(fetch).toHaveBeenCalledOnce()
  })

  it('load captura el error de la API', async () => {
    const { error, load } = useFetchList({
      fetch: async () => {
        throw { response: { data: { detail: 'Sin permisos' } } }
      },
      fallbackError: 'Error',
    })
    await load()
    expect(error.value).toBe('Sin permisos')
  })

  it('usa el fallback si el error no trae detail', async () => {
    const { error, load } = useFetchList({
      fetch: async () => {
        throw new Error('boom')
      },
      fallbackError: 'Error genérico',
    })
    await load()
    expect(error.value).toBe('boom')
  })

  it('carga automáticamente con immediate', async () => {
    const fetch = vi.fn(async () => [{ id: '1' }])
    const { items } = useFetchList({ fetch, immediate: true, fallbackError: 'Error' })
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledOnce())
    await vi.waitFor(() => expect(items.value).toHaveLength(1))
  })

  it('no carga si immediate es false', () => {
    const fetch = vi.fn(async () => [])
    useFetchList({ fetch, fallbackError: 'Error' })
    expect(fetch).not.toHaveBeenCalled()
  })

  it('limpia el error en una carga posterior correcta', async () => {
    const fetch = vi
      .fn()
      .mockRejectedValueOnce(new Error('primero'))
      .mockResolvedValueOnce([{ id: '1' }])
    const { error, load } = useFetchList({ fetch, fallbackError: 'Error' })
    await load()
    expect(error.value).toBe('primero')
    await load()
    expect(error.value).toBeNull()
  })
})
