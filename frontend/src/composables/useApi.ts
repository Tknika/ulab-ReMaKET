import { ref } from 'vue'
import { apiErrorMessage } from '@/utils/apiError'

/**
 * Ejecuta una acción asíncrona gestionando estado de carga y error.
 *
 * Uso:
 *   const { loading, error, run } = useAsyncAction()
 *   await run(() => createUser(dto), t('common.error_generic'))
 */
export function useAsyncAction() {
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function run<T>(fn: () => Promise<T>, fallback: string): Promise<T | null> {
    loading.value = true
    error.value = null
    try {
      return await fn()
    } catch (e: unknown) {
      error.value = apiErrorMessage(e, fallback)
      return null
    } finally {
      loading.value = false
    }
  }

  return { loading, error, run }
}

/**
 * Envuelve una función asíncrona con estado de carga/error y resultado.
 */
export function useApi<T, Args extends unknown[]>(
  fn: (...args: Args) => Promise<T>,
  fallback = 'Error desconocido'
) {
  const data = ref<T | null>(null) as { value: T | null }
  const { loading, error, run } = useAsyncAction()

  async function execute(...args: Args): Promise<T | null> {
    const result = await run(() => fn(...args), fallback)
    data.value = result
    return result
  }

  return { data, loading, error, execute }
}
