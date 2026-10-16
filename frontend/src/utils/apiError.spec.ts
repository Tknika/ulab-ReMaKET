import { describe, expect, it } from 'vitest'
import { apiErrorMessage } from '@/utils/apiError'

const FALLBACK = 'Error genérico'

describe('apiErrorMessage', () => {
  it('extrae el detail de una respuesta axios', () => {
    const error = { response: { data: { detail: 'Usuario no encontrado' } } }
    expect(apiErrorMessage(error, FALLBACK)).toBe('Usuario no encontrado')
  })

  it('usa el mensaje del Error cuando no hay respuesta', () => {
    expect(apiErrorMessage(new Error('Fallo de red'), FALLBACK)).toBe('Fallo de red')
  })

  it('da prioridad al detail sobre el message', () => {
    const error = {
      response: { data: { detail: 'Detalle del servidor' } },
      message: 'Request failed with status code 400',
    }
    expect(apiErrorMessage(error, FALLBACK)).toBe('Detalle del servidor')
  })

  it('usa el fallback cuando el error no tiene información', () => {
    expect(apiErrorMessage({}, FALLBACK)).toBe(FALLBACK)
  })

  it('usa el fallback con null y undefined', () => {
    expect(apiErrorMessage(null, FALLBACK)).toBe(FALLBACK)
    expect(apiErrorMessage(undefined, FALLBACK)).toBe(FALLBACK)
  })

  it('usa el fallback cuando la respuesta no trae detail', () => {
    expect(apiErrorMessage({ response: { data: {} } }, FALLBACK)).toBe(FALLBACK)
  })

  it('maneja errores lanzados como string', () => {
    expect(apiErrorMessage('algo falló', FALLBACK)).toBe(FALLBACK)
  })

  it('maneja respuestas sin data', () => {
    expect(apiErrorMessage({ response: {} }, FALLBACK)).toBe(FALLBACK)
  })
})
