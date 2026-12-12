import { onBeforeUnmount, watch, type WatchSource } from 'vue'
import { useQueryClient, type QueryKey } from '@tanstack/vue-query'

/** Lo máximo que admite `setTimeout`. */
const MAX_DELAY_MS = 2 ** 31 - 1

/**
 * Invalida `queryKey` al llegar la primera de unas horas futuras (ISO), con un
 * único `setTimeout` que se reprograma cuando cambian.
 *
 * Es para lo que cambia solo con la hora, sin que nadie escriba en la base de
 * datos (p. ej. una reserva que pasa de «se preparará a las…» a «se está
 * preparando» al llegar `access_from`): lo demás llega con los avisos del
 * servidor, sin temporizadores.
 */
export function useInvalidateAt(times: WatchSource<(string | null | undefined)[]>, queryKey: QueryKey): void {
  const queryClient = useQueryClient()
  let timer: ReturnType<typeof setTimeout> | undefined
  watch(
    times,
    (list) => {
      clearTimeout(timer)
      const now = Date.now()
      const next = Math.min(...list.map((iso) => (iso ? Date.parse(iso) : Infinity)).filter((at) => at > now))
      if (Number.isFinite(next)) {
        // Un segundo de margen: el servidor ya da el estado nuevo.
        timer = setTimeout(() => void queryClient.invalidateQueries({ queryKey }), Math.min(next - now + 1_000, MAX_DELAY_MS))
      }
    },
    { immediate: true },
  )
  onBeforeUnmount(() => clearTimeout(timer))
}
