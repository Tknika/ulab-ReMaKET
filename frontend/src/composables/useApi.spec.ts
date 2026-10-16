import { describe, expect, it } from 'vitest'
import { useAsyncAction, useApi } from '@/composables/useApi'

describe('useAsyncAction', () => {
  it('empieza en estado de reposo', () => {
    const { loading, error } = useAsyncAction()
    expect(loading.value).toBe(false)
    expect(error.value).toBeNull()
  })

  it('devuelve el resultado y limpia el loading en éxito', async () => {
    const { loading, error, run } = useAsyncAction()
    const result = await run(async () => 42, 'fallback')
    expect(result).toBe(42)
    expect(loading.value).toBe(false)
    expect(error.value).toBeNull()
  })

  it('captura el error de la API y usa el fallback', async () => {
    const { loading, error, run } = useAsyncAction()
    const result = await run(async () => {
      throw { response: { data: { detail: 'Detalle del servidor' } } }
    }, 'fallback')
    expect(result).toBeNull()
    expect(error.value).toBe('Detalle del servidor')
    expect(loading.value).toBe(false)
  })

  it('usa el fallback cuando el error no trae detail', async () => {
    const { error, run } = useAsyncAction()
    await run(async () => {
      throw new Error('boom')
    }, 'fallback')
    expect(error.value).toBe('boom')
  })

  it('pone loading a true durante la ejecución', async () => {
    const { loading, run } = useAsyncAction()
    let loadingDuringRun = false
    await run(async () => {
      loadingDuringRun = loading.value
      return null
    }, 'fallback')
    expect(loadingDuringRun).toBe(true)
    expect(loading.value).toBe(false)
  })

  it('limpia el error de una ejecución anterior', async () => {
    const { error, run } = useAsyncAction()
    await run(async () => {
      throw new Error('primero')
    }, 'fallback')
    expect(error.value).toBe('primero')
    await run(async () => 'ok', 'fallback')
    expect(error.value).toBeNull()
  })
})

describe('useApi', () => {
  it('guarda el resultado en data', async () => {
    const { data, execute } = useApi(async () => 'resultado', 'fallback')
    await execute()
    expect(data.value).toBe('resultado')
  })

  it('pasa los argumentos a la función envuelta', async () => {
    const { data, execute } = useApi(
      async (a: number, b: number) => a + b,
      'fallback'
    )
    await execute(2, 3)
    expect(data.value).toBe(5)
  })

  it('expone el error sin romper la ejecución', async () => {
    const { data, error, execute } = useApi(async () => {
      throw { response: { data: { detail: 'fallo controlado' } } }
    }, 'fallback')
    const result = await execute()
    expect(result).toBeNull()
    expect(data.value).toBeNull()
    expect(error.value).toBe('fallo controlado')
  })
})
