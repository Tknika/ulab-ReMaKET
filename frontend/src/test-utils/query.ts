import { VueQueryPlugin, type QueryClient } from '@tanstack/vue-query'
import type { Plugin } from 'vue'
import { createQueryClient } from '@/queries/client'

/**
 * Caché de datos nueva para un test (con la misma configuración que la
 * aplicación) y el plugin para montarla: `global: { plugins: [query.plugin] }`.
 */
export function createTestQuery(): { client: QueryClient; plugin: [Plugin, { queryClient: QueryClient }] } {
  const client = createQueryClient()
  return { client, plugin: [VueQueryPlugin, { queryClient: client }] }
}
