import { ref, type Ref } from 'vue'
import { apiErrorMessage } from '@/utils/apiError'

export interface UseCrudOptions<T, TInput> {
  /** Lista los elementos. */
  list: () => Promise<T[]>
  /** Crea un elemento. */
  create: (dto: TInput) => Promise<unknown>
  /** Actualiza un elemento. */
  update: (id: string, dto: TInput) => Promise<unknown>
  /** Elimina un elemento. */
  remove: (id: string) => Promise<unknown>
  /** Mensajes traducidos para los avisos de éxito. */
  messages?: {
    created?: string
    updated?: string
    deleted?: string
  }
  fallbackError?: string
  /** Pide confirmación antes de borrar (normalmente `window.confirm`). */
  confirmDelete?: () => boolean
}

export interface UseCrudReturn<T, TInput> {
  items: Ref<T[]>
  loading: Ref<boolean>
  saving: Ref<boolean>
  error: Ref<string | null>
  success: Ref<string | null>
  load: () => Promise<void>
  save: (id: string | null, dto: TInput) => Promise<boolean>
  destroy: (id: string) => Promise<boolean>
  clearMessages: () => void
}

/**
 * Estado y operaciones compartidas de un CRUD.
 *
 * Uso:
 *   const crud = useCrud({
 *     list: listCenters, create: createCenter,
 *     update: updateCenter, remove: deleteCenter,
 *     messages: { created: t('centers.created'), ... },
 *     confirmDelete: () => confirm(t('common.confirm_delete')),
 *   })
 */
export function useCrud<T, TInput>({
  list,
  create,
  update,
  remove,
  messages = {},
  fallbackError = 'Error desconocido',
  confirmDelete,
}: UseCrudOptions<T, TInput>): UseCrudReturn<T, TInput> {
  const items = ref<T[]>([]) as Ref<T[]>
  const loading = ref(false)
  const saving = ref(false)
  const error = ref<string | null>(null)
  const success = ref<string | null>(null)

  function clearMessages(): void {
    error.value = null
    success.value = null
  }

  async function load(): Promise<void> {
    loading.value = true
    try {
      items.value = await list()
    } catch (e: unknown) {
      error.value = apiErrorMessage(e, fallbackError)
    } finally {
      loading.value = false
    }
  }

  async function save(id: string | null, dto: TInput): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      if (id) {
        await update(id, dto)
        if (messages.updated) success.value = messages.updated
      } else {
        await create(dto)
        if (messages.created) success.value = messages.created
      }
      await load()
      return true
    } catch (e: unknown) {
      error.value = apiErrorMessage(e, fallbackError)
      return false
    } finally {
      saving.value = false
    }
  }

  async function destroy(id: string): Promise<boolean> {
    if (confirmDelete && !confirmDelete()) return false
    error.value = null
    try {
      await remove(id)
      if (messages.deleted) success.value = messages.deleted
      await load()
      return true
    } catch (e: unknown) {
      error.value = apiErrorMessage(e, fallbackError)
      return false
    }
  }

  return { items, loading, saving, error, success, load, save, destroy, clearMessages }
}
