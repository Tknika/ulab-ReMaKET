/**
 * Extracción centralizada del mensaje de error de la API.
 *
 * Sustituye el patrón repetido en componentes:
 *   (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? fallback
 */

type ApiErrorShape = {
  response?: { data?: { detail?: string } }
  message?: string
}

export function apiErrorMessage(e: unknown, fallback: string): string {
  const err = e as ApiErrorShape
  return err?.response?.data?.detail ?? err?.message ?? fallback
}
