import { QueryClient } from '@tanstack/vue-query'

/**
 * Opciones de las lecturas de datos. Los datos solo se vuelven a pedir cuando
 * un evento del servidor invalida su clave (`src/queries/events.ts`), nunca
 * por tiempo ni al volver a la pestaña.
 */
export const QUERY_DEFAULTS = {
  queries: {
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    // Sin reintentos: un 401 lo gestiona el interceptor de axios (redirige).
    retry: false,
  },
} as const

export function createQueryClient(): QueryClient {
  return new QueryClient({ defaultOptions: QUERY_DEFAULTS })
}

/** La caché de la aplicación (una por pestaña). */
export const queryClient = createQueryClient()
