import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'
import { QueryObserver } from '@tanstack/vue-query'
import { createQueryClient } from '@/queries/client'
import { queryKeys } from '@/queries/keys'
import type { ServerEvent } from '@/queries/events'

const auth = { token: ref<string | null>('t1'), isAuthenticated: ref(true) }
vi.mock('@/composables/useAuth', () => ({ useAuth: () => auth }))
vi.mock('@/utils/auth', () => ({ getAuthToken: () => auth.token.value }))
const handleUnauthorized = vi.fn()
vi.mock('@/api/axios', () => ({
  default: { defaults: { baseURL: '/api' } },
  handleUnauthorized: () => handleUnauthorized(),
}))
vi.mock('@/router', () => ({ default: { afterEach: () => () => undefined } }))

/** Un router de mentira: `navigate()` hace lo que una navegación con sus `afterEach`. */
function fakeRouter() {
  let hooks: (() => Promise<void>)[] = []
  return {
    afterEach(hook: () => Promise<void>) {
      hooks.push(hook)
      return () => {
        hooks = hooks.filter((h) => h !== hook)
      }
    },
    async navigate() {
      for (const hook of [...hooks]) await hook()
    },
  }
}

import {
  HIDDEN_CLOSE_MS,
  RETRY_MAX_MS,
  SILENCE_MS,
  STABLE_MS,
  createServerEvents,
  parseBlock,
  useServerEvents,
} from '@/composables/useServerEvents'

const HELLO = 'data: {"type": "hello", "version": "1.0.0"}\n\n'

/** Una respuesta de `fetch` con un stream que el test controla. */
interface FakeStream {
  url: string
  headers: Record<string, string>
  send: (text: string) => void
  close: () => void
  aborted: boolean
}

function fakeFetch(statuses: number[] = []) {
  const streams: FakeStream[] = []
  const fn = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    const status = statuses.shift() ?? 200
    let controller!: ReadableStreamDefaultController<Uint8Array>
    const body = new ReadableStream<Uint8Array>({ start: (c) => void (controller = c) })
    const encoder = new TextEncoder()
    const stream: FakeStream = {
      url: String(url),
      headers: init?.headers as Record<string, string>,
      send: (text) => controller.enqueue(encoder.encode(text)),
      close: () => controller.close(),
      aborted: false,
    }
    init?.signal?.addEventListener('abort', () => {
      stream.aborted = true
      controller.error(new DOMException('aborted', 'AbortError'))
    })
    streams.push(stream)
    return { status, ok: status >= 200 && status < 300, body } as Response
  })
  return { fn, streams, last: () => streams[streams.length - 1] }
}

function client(fetchMock: ReturnType<typeof fakeFetch>) {
  const events: ServerEvent[] = []
  const onUnauthorized = vi.fn()
  const sse = createServerEvents({
    url: '/api/events',
    getToken: () => auth.token.value,
    onEvent: (e) => events.push(e),
    onUnauthorized,
    fetch: fetchMock.fn as unknown as typeof fetch,
  })
  return { sse, events, onUnauthorized, types: () => events.map((e) => e.type) }
}

let hidden = false

beforeEach(() => {
  vi.useFakeTimers()
  vi.spyOn(Math, 'random').mockReturnValue(1) // sin aleatoriedad en el backoff
  auth.token.value = 't1'
  auth.isAuthenticated.value = true
  hidden = false
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden })
})
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('parseBlock', () => {
  it('lee el evento de las líneas data e ignora los comentarios', () => {
    expect(parseBlock('data: {"type": "resync"}')).toEqual({ type: 'resync' })
    expect(parseBlock('data:{"type":"gateway.changed",\ndata:"gateway_id":"g1"}')).toEqual({
      type: 'gateway.changed',
      gateway_id: 'g1',
    })
    expect(parseBlock(': ping')).toBeNull()
    expect(parseBlock('data: no es json')).toBeNull()
    expect(parseBlock('data: {"sin": "tipo"}')).toBeNull()
  })
})

describe('createServerEvents', () => {
  it('lee el stream con el token en la cabecera, aunque los eventos lleguen partidos', async () => {
    const f = fakeFetch()
    const { sse, events } = client(f)
    sse.start()
    await vi.advanceTimersByTimeAsync(0)
    expect(f.last().url).toBe('/api/events')
    expect(f.last().headers.Authorization).toBe('Bearer t1')

    f.last().send(HELLO + ': ping\n\ndata: {"type": "gateway.chan')
    f.last().send('ged", "gateway_id": "g1"}\r\n\r\n')
    await vi.advanceTimersByTimeAsync(0)
    expect(events).toEqual([
      { type: 'hello', version: '1.0.0' },
      { type: 'gateway.changed', gateway_id: 'g1' },
    ])
    sse.stop()
    expect(f.last().aborted).toBe(true)
  })

  it('si falla, reconecta con esperas cada vez más largas, hasta un máximo', async () => {
    const f = fakeFetch([503, 503, 429, 503, 503, 503, 503])
    const { sse } = client(f)
    sse.start()
    await vi.advanceTimersByTimeAsync(0)
    expect(f.fn).toHaveBeenCalledTimes(1)
    for (const [wait, calls] of [[1_000, 2], [2_000, 3], [4_000, 4], [8_000, 5], [16_000, 6], [RETRY_MAX_MS, 7], [RETRY_MAX_MS, 8]]) {
      await vi.advanceTimersByTimeAsync(wait - 1)
      expect(f.fn).toHaveBeenCalledTimes(calls - 1)
      await vi.advanceTimersByTimeAsync(1)
      expect(f.fn).toHaveBeenCalledTimes(calls)
    }
    sse.stop()
  })

  it('cuando el servidor cierra una conexión que ha durado, reconecta al momento y pide resync', async () => {
    const f = fakeFetch()
    const { sse, types } = client(f)
    sse.start()
    await vi.advanceTimersByTimeAsync(0)
    f.last().send(HELLO)
    await vi.advanceTimersByTimeAsync(STABLE_MS)
    f.last().send(': ping\n\n')
    f.last().close()
    await vi.advanceTimersByTimeAsync(0)
    expect(f.fn).toHaveBeenCalledTimes(2)

    f.last().send(HELLO)
    await vi.advanceTimersByTimeAsync(0)
    // El primer hello no pide nada: los datos se acaban de cargar.
    expect(types()).toEqual(['hello', 'resync', 'hello'])
    sse.stop()
  })

  it('una conexión que se cierra enseguida no reconecta en bucle', async () => {
    const f = fakeFetch()
    const { sse } = client(f)
    sse.start()
    await vi.advanceTimersByTimeAsync(0)
    f.last().send(HELLO)
    f.last().close()
    await vi.advanceTimersByTimeAsync(0)
    expect(f.fn).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1_000)
    expect(f.fn).toHaveBeenCalledTimes(2)
    sse.stop()
  })

  it('con un 401 avisa y no vuelve a intentarlo', async () => {
    const f = fakeFetch([401])
    const { sse, onUnauthorized } = client(f)
    sse.start()
    await vi.advanceTimersByTimeAsync(0)
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
    // Con el token rechazado: si la pestaña ya usa otro, no se cierra nada.
    expect(onUnauthorized).toHaveBeenCalledWith(auth.token.value)
    expect(sse.running).toBe(false)
    await vi.advanceTimersByTimeAsync(10 * 60_000)
    expect(f.fn).toHaveBeenCalledTimes(1)
  })

  it('si deja de recibir hasta los ping, da la conexión por muerta y reconecta', async () => {
    const f = fakeFetch()
    const { sse } = client(f)
    sse.start()
    await vi.advanceTimersByTimeAsync(0)
    f.last().send(HELLO)
    await vi.advanceTimersByTimeAsync(SILENCE_MS - 1)
    expect(f.last().aborted).toBe(false)
    await vi.advanceTimersByTimeAsync(1)
    expect(f.streams[0].aborted).toBe(true)
    await vi.advanceTimersByTimeAsync(1_000)
    expect(f.fn).toHaveBeenCalledTimes(2)
    sse.stop()
  })

  it('si el servidor no llega a responder, también lo da por muerto', async () => {
    const calls: AbortSignal[] = []
    const hanging = {
      fn: vi.fn((_url: RequestInfo | URL, init?: RequestInit) => {
        calls.push(init!.signal!)
        return new Promise<Response>((_resolve, reject) =>
          init!.signal!.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError'))),
        )
      }),
    } as unknown as ReturnType<typeof fakeFetch>
    const { sse } = client(hanging)
    sse.start()
    await vi.advanceTimersByTimeAsync(SILENCE_MS)
    expect(calls[0].aborted).toBe(true)
    await vi.advanceTimersByTimeAsync(1_000)
    expect(hanging.fn).toHaveBeenCalledTimes(2)
    sse.stop()
  })

  it('sin token no conecta', async () => {
    auth.token.value = null
    const f = fakeFetch()
    const { sse } = client(f)
    sse.start()
    await vi.advanceTimersByTimeAsync(0)
    expect(f.fn).not.toHaveBeenCalled()
  })
})

describe('useServerEvents', () => {
  function setup() {
    const f = fakeFetch()
    vi.stubGlobal('fetch', f.fn)
    const queries = createQueryClient()
    queries.setQueryData(queryKeys.myReservations, [])
    const router = fakeRouter()
    const notice = { serverVersion: vi.fn() }
    const scope = effectScope()
    scope.run(() => useServerEvents(queries, router, notice))
    return { f, queries, scope, router, notice }
  }

  afterEach(() => vi.unstubAllGlobals())

  it('aplica los eventos a la caché', async () => {
    const { f, queries, scope } = setup()
    await vi.advanceTimersByTimeAsync(0)
    expect(f.last().url).toBe('/api/events')
    f.last().send(HELLO + 'data: {"type": "reservation.changed", "reservation_id": "r1"}\n\n')
    await vi.advanceTimersByTimeAsync(0)
    expect(queries.getQueryState(queryKeys.myReservations)?.isInvalidated).toBe(true)
    scope.stop()
    expect(f.last().aborted).toBe(true)
  })

  it('pasa la versión de cada hello al aviso de nueva versión', async () => {
    const { f, scope, notice } = setup()
    await vi.advanceTimersByTimeAsync(0)
    f.last().send(HELLO)
    await vi.advanceTimersByTimeAsync(0)
    expect(notice.serverVersion).toHaveBeenLastCalledWith('1.0.0')
    // Tras un despliegue, la conexión nueva saluda con otra versión.
    f.last().close()
    await vi.advanceTimersByTimeAsync(RETRY_MAX_MS)
    f.last().send('data: {"type": "hello", "version": "2.0.0"}\n\n')
    await vi.advanceTimersByTimeAsync(0)
    expect(notice.serverVersion).toHaveBeenLastCalledWith('2.0.0')
    expect(notice.serverVersion).toHaveBeenCalledTimes(2)
    scope.stop()
  })

  it('al cambiar el token (p. ej. al suplantar) reinicia el stream y vacía la caché', async () => {
    const { f, queries, scope, router } = setup()
    // Una pantalla montada con sus datos.
    const fetchData = vi.fn(async () => ['de t1'])
    const observer = new QueryObserver(queries, { queryKey: queryKeys.myReservations, queryFn: fetchData })
    const unsubscribe = observer.subscribe(() => undefined)
    await vi.advanceTimersByTimeAsync(0)
    auth.token.value = 't2'
    await nextTick()
    await vi.advanceTimersByTimeAsync(0)
    expect(f.streams[0].aborted).toBe(true)
    expect(f.last().headers.Authorization).toBe('Bearer t2')
    expect(queries.getQueryData(queryKeys.myReservations)).toBeUndefined()
    // La pantalla de antes no vuelve a pedir sus datos con el token nuevo
    // (podría no tener permiso): lo hace tras la navegación que sigue.
    expect(fetchData).not.toHaveBeenCalled()
    await router.navigate()
    await vi.advanceTimersByTimeAsync(0)
    expect(fetchData).toHaveBeenCalledTimes(1)
    unsubscribe()

    // Al cerrar la sesión, se cierra y no vuelve a abrirse.
    queries.setQueryData(queryKeys.myReservations, [])
    auth.token.value = null
    auth.isAuthenticated.value = false
    await nextTick()
    await vi.advanceTimersByTimeAsync(60_000)
    expect(f.last().aborted).toBe(true)
    expect(f.fn).toHaveBeenCalledTimes(2)
    expect(queries.getQueryCache().getAll()).toHaveLength(0)
    scope.stop()
  })

  it('una pestaña oculta cierra el stream pasados unos minutos y, al volver, reconecta y pide resync', async () => {
    const { f, queries, scope } = setup()
    await vi.advanceTimersByTimeAsync(0)
    f.last().send(HELLO)
    await vi.advanceTimersByTimeAsync(0)

    hidden = true
    document.dispatchEvent(new Event('visibilitychange'))
    // Mantiene el stream vivo con los ping mientras no pasa el tiempo.
    for (let t = 0; t < HIDDEN_CLOSE_MS - 20_000; t += 20_000) {
      f.last().send(': ping\n\n')
      await vi.advanceTimersByTimeAsync(20_000)
    }
    expect(f.last().aborted).toBe(false)
    await vi.advanceTimersByTimeAsync(20_000)
    expect(f.last().aborted).toBe(true)
    await vi.advanceTimersByTimeAsync(10 * 60_000)
    expect(f.fn).toHaveBeenCalledTimes(1)

    const invalidate = vi.spyOn(queries, 'invalidateQueries')
    hidden = false
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(0)
    expect(f.fn).toHaveBeenCalledTimes(2)
    expect(invalidate).not.toHaveBeenCalled()
    f.last().send(HELLO)
    await vi.advanceTimersByTimeAsync(0)
    expect(invalidate).toHaveBeenCalledWith() // resync: todas las claves
    scope.stop()
  })

  it('si la pestaña vuelve a verse antes de tiempo, no corta el stream', async () => {
    const { f, scope } = setup()
    await vi.advanceTimersByTimeAsync(0)
    f.last().send(HELLO)
    hidden = true
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(20_000)
    hidden = false
    document.dispatchEvent(new Event('visibilitychange'))
    for (let t = 0; t < HIDDEN_CLOSE_MS; t += 20_000) {
      f.last().send(': ping\n\n')
      await vi.advanceTimersByTimeAsync(20_000)
    }
    expect(f.fn).toHaveBeenCalledTimes(1)
    expect(f.last().aborted).toBe(false)
    scope.stop()
  })

  it('con un 401 hace lo mismo que el resto de la web', async () => {
    const f = fakeFetch([401])
    vi.stubGlobal('fetch', f.fn)
    const scope = effectScope()
    scope.run(() => useServerEvents(createQueryClient()))
    await vi.advanceTimersByTimeAsync(0)
    expect(handleUnauthorized).toHaveBeenCalledTimes(1)
    scope.stop()
  })
})
