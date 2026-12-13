import { getCurrentScope, nextTick, onScopeDispose, watch } from 'vue'
import type { QueryClient } from '@tanstack/vue-query'
import apiClient, { handleUnauthorized } from '@/api/axios'
import { useAuth } from '@/composables/useAuth'
import { useNewVersion, type VersionNotice } from '@/composables/useNewVersion'
import { queryClient } from '@/queries/client'
import { applyServerEvent, type ServerEvent } from '@/queries/events'
import appRouter from '@/router'
import { getAuthToken } from '@/utils/auth'

/** Primera espera antes de reconectar tras un fallo; se dobla en cada intento. */
export const RETRY_MIN_MS = 1_000
export const RETRY_MAX_MS = 30_000
/** Una conexión que ha durado esto se da por buena: al cerrarse, se reconecta sin esperar. */
export const STABLE_MS = 30_000
/** Sin recibir nada (ni el `: ping` de cada 20 s) en este tiempo, la conexión se da por muerta. */
export const SILENCE_MS = 45_000
/** Una pestaña oculta cierra el stream pasado este tiempo, y lo reabre al volver a verse. */
export const HIDDEN_CLOSE_MS = 5 * 60_000

export interface ServerEventsOptions {
  url: string
  /** Token actual de la pestaña (se lee en cada conexión). */
  getToken: () => string | null
  onEvent: (event: ServerEvent) => void
  /** La API ha rechazado el token (el que se pasa): el stream se detiene. */
  onUnauthorized: (token: string) => void
  fetch?: typeof fetch
}

export interface ServerEvents {
  /** Abre el stream de una sesión nueva. */
  start: () => void
  /** Reabre el stream de la misma sesión (p. ej. al volver a la pestaña): pedirá `resync`. */
  resume: () => void
  stop: () => void
  readonly running: boolean
}

/** Un bloque de `text/event-stream`: el evento de sus líneas `data:`, o `null` (p. ej. `: ping`). */
export function parseBlock(block: string): ServerEvent | null {
  const data = block
    .split('\n')
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).replace(/^ /, ''))
    .join('\n')
  if (!data) return null
  try {
    const event: unknown = JSON.parse(data)
    return event && typeof event === 'object' && typeof (event as ServerEvent).type === 'string'
      ? (event as ServerEvent)
      : null
  } catch {
    return null
  }
}

/**
 * Cliente de `GET /api/events` (Server-Sent Events), sin Vue.
 *
 * Lo lee con `fetch` y la cabecera `Authorization` (`EventSource` no admite
 * cabeceras). Si la conexión se corta, reconecta con *backoff*; cuando la
 * cierra el servidor tras su vida normal (unos 10 minutos), al momento. Al
 * reconectar, el `hello` del servidor se convierte en un `resync`: se han
 * podido perder eventos mientras tanto.
 */
export function createServerEvents(options: ServerEventsOptions): ServerEvents {
  const fetchFn = options.fetch ?? ((...args: Parameters<typeof fetch>) => fetch(...args))
  let current: AbortController | null = null
  let retryTimer: ReturnType<typeof setTimeout> | undefined
  let silenceTimer: ReturnType<typeof setTimeout> | undefined
  let attempt = 0
  let running = false
  /** Ya ha llegado un `hello` en esta sesión: el siguiente es una reconexión. */
  let greeted = false

  function backoff(): number {
    const delay = Math.min(RETRY_MAX_MS, RETRY_MIN_MS * 2 ** attempt)
    attempt += 1
    return delay / 2 + Math.random() * (delay / 2)
  }

  function schedule(delay: number): void {
    clearTimeout(retryTimer)
    retryTimer = setTimeout(() => void connect(), delay)
  }

  async function connect(): Promise<void> {
    const token = options.getToken()
    if (!running || !token) return
    const controller = new AbortController()
    current = controller
    const alive = () => running && current === controller
    const watchSilence = () => {
      clearTimeout(silenceTimer)
      silenceTimer = setTimeout(() => controller.abort(), SILENCE_MS)
    }
    let openedAt: number | null = null
    try {
      // También si el servidor no llega a responder.
      watchSilence()
      const response = await fetchFn(options.url, {
        headers: { Authorization: `Bearer ${token}`, Accept: 'text/event-stream' },
        cache: 'no-store',
        signal: controller.signal,
      })
      if (!alive()) return
      if (response.status === 401) {
        stop()
        options.onUnauthorized(token)
        return
      }
      if (!response.ok || !response.body) throw new Error(`HTTP ${response.status}`)
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      for (;;) {
        const { done, value } = await reader.read()
        if (done || !alive()) break
        watchSilence()
        buffer += decoder.decode(value, { stream: true }).replace(/\r\n?/g, '\n')
        let end: number
        while ((end = buffer.indexOf('\n\n')) >= 0) {
          const event = parseBlock(buffer.slice(0, end))
          buffer = buffer.slice(end + 2)
          if (!event || !alive()) continue
          if (event.type === 'hello') {
            openedAt = Date.now()
            if (greeted) options.onEvent({ type: 'resync' })
            greeted = true
          }
          options.onEvent(event)
        }
      }
    } catch {
      // Sin red, cortada o abortada por silencio: se reconecta abajo.
    } finally {
      clearTimeout(silenceTimer)
    }
    if (!alive()) return
    current = null
    if (openedAt !== null && Date.now() - openedAt >= STABLE_MS) {
      attempt = 0
      schedule(0)
    } else {
      schedule(backoff())
    }
  }

  function open(fresh: boolean): void {
    stop()
    running = true
    attempt = 0
    if (fresh) greeted = false
    void connect()
  }

  function stop(): void {
    running = false
    clearTimeout(retryTimer)
    clearTimeout(silenceTimer)
    current?.abort()
    current = null
  }

  return {
    start: () => open(true),
    resume: () => open(false),
    stop,
    get running() {
      return running
    },
  }
}

/**
 * Mantiene abierto el stream de eventos de la pestaña mientras hay sesión, y
 * aplica cada evento a la caché de datos (`src/queries/events.ts`). Se usa una
 * vez, en `App.vue`: las pantallas no saben que existe.
 *
 * - Se abre tras el login y se reinicia cuando cambia el token (login, logout,
 *   empezar o terminar de suplantar). La caché es del usuario: con otro token
 *   se vacía, sin volver a pedir nada hasta la navegación que sigue a todo
 *   cambio de sesión (la pantalla que aún se ve es la de antes, y con el token
 *   nuevo podría no tener permiso: p. ej. la del profesorado al dejar de
 *   suplantar).
 * - En una pestaña oculta se cierra pasados unos minutos; al volver, reabre y
 *   vuelve a pedir lo que hay en pantalla.
 * - El `hello` de cada conexión trae la versión desplegada: si no es la del
 *   bundle, se avisa de que hay una versión nueva (`useNewVersion`).
 */
export function useServerEvents(
  client: QueryClient = queryClient,
  router: { afterEach: (hook: () => Promise<void>) => () => void } = appRouter,
  notice: Pick<VersionNotice, 'serverVersion'> = useNewVersion(),
): ServerEvents {
  const { token, isAuthenticated } = useAuth()
  const events = createServerEvents({
    url: `${apiClient.defaults.baseURL ?? ''}/events`,
    getToken: getAuthToken,
    onEvent: (event) => {
      if (event.type === 'hello') notice.serverVersion(event.version)
      void applyServerEvent(client, event)
    },
    onUnauthorized: handleUnauthorized,
  })
  let hiddenTimer: ReturnType<typeof setTimeout> | undefined
  let paused = false

  watch(token, async (now, before) => {
    if (now === before) return
    await client.cancelQueries()
    if (!now) {
      client.clear()
      return
    }
    for (const query of client.getQueryCache().getAll()) query.reset()
    // Tras la navegación (y el render de la pantalla nueva), se pide lo que siga
    // en pantalla; lo recién montado ya lo está pidiendo y no se repite.
    const off = router.afterEach(async () => {
      off()
      await nextTick()
      await client.refetchQueries({ type: 'active' }, { cancelRefetch: false })
    })
  })

  const session = () => (isAuthenticated.value ? token.value : null)
  watch(
    session,
    (active) => {
      clearTimeout(hiddenTimer)
      paused = false
      events.stop()
      if (!active) return
      events.start()
      if (document.hidden) onVisibilityChange()
    },
    { immediate: true },
  )

  function onVisibilityChange(): void {
    clearTimeout(hiddenTimer)
    if (document.hidden) {
      hiddenTimer = setTimeout(() => {
        if (!events.running) return
        events.stop()
        paused = true
      }, HIDDEN_CLOSE_MS)
    } else if (paused) {
      paused = false
      if (session()) events.resume()
    }
  }
  document.addEventListener('visibilitychange', onVisibilityChange)

  if (getCurrentScope()) {
    onScopeDispose(() => {
      clearTimeout(hiddenTimer)
      document.removeEventListener('visibilitychange', onVisibilityChange)
      events.stop()
    })
  }
  return events
}
