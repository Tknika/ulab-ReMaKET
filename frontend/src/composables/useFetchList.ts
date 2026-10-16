import { ref, type Ref } from 'vue'
import { apiErrorMessage } from '@/utils/apiError'

export interface UseFetchListOptions<T> {
  /** Carga los elementos desde la API. */
  fetch: () => Promise<T[]>
  /** Carga automáticamente al crear el composable. */
  immediate?: boolean
  /** Mensaje de error por defecto. */
  fallbackError?: string
}

export interface UseFetchListReturn<T> {
  items: Ref<T[]>
  loading: Ref<boolean>
  error: Ref<string | null>
  load: () => Promise<void>
}

/**
 * Estado compartido para listados: carga inicial, `loading` y `error`.
 *
 * Uso:
 *   const { items, loading, error, load } = useFetchList({
 *     fetch: listCenters,
 *     immediate: true,
 *     fallbackError: t('common.error_generic'),
 *   })
 */
export function useFetchList<T>({
  fetch,
  immediate = false,
  fallbackError = 'Error desconocido',
}: UseFetchListOptions<T>): UseFetchListReturn<T> {
  const items = ref<T[]>([]) as Ref<T[]>
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function load(): Promise<void> {
    loading.value = true
    error.value = null
    try {
      items.value = await fetch()
    } catch (e: unknown) {
      error.value = apiErrorMessage(e, fallbackError)
    } finally {
      loading.value = false
    }
  }

  if (immediate) {
    void load()
  }

  return { items, loading, error, load }
}
