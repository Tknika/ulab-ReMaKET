import { computed, readonly, ref, type ComputedRef, type Ref } from 'vue'

/**
 * Versión de este bundle: el commit con el que se construyó, el mismo que la
 * imagen de la API (build arg `REMAKET_VERSION`). Con `npm run dev` y en los
 * tests, "dev".
 */
export const BUNDLE_VERSION: string = import.meta.env.VITE_APP_VERSION || 'dev'

/** Versión del servidor por la que esta pestaña ya ha recargado (`sessionStorage`). */
export const RELOADED_KEY = 'remaket.reloadedForVersion'
/** Bundle con el que esta pestaña ya ha recargado porque no encontraba una pantalla (`sessionStorage`). */
export const CHUNK_RELOADED_KEY = 'remaket.reloadedForMissingChunk'

/**
 * Error al cargar el código de una pantalla (las rutas se cargan bajo demanda):
 * el mensaje de cada navegador al no encontrar el módulo, o el de Vite al no
 * poder cargar su CSS.
 */
export function isChunkLoadError(error: unknown): boolean {
  const message = error instanceof Error ? error.message : String(error)
  return /dynamically imported module|Importing a module script failed|Unable to preload CSS/i.test(message)
}

type VersionStorage = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>

export interface VersionNoticeOptions {
  /** Versión del bundle que se está ejecutando. */
  bundle: string
  /** Dónde recordar que la pestaña ya ha recargado (por pestaña: `sessionStorage`). */
  storage?: VersionStorage | null
  reload?: () => void
  /** Carga de cero una dirección de la web (por defecto, `window.location.assign`). */
  navigate?: (url: string) => void
  /** ¿Hay red? (por defecto, `navigator.onLine`). */
  online?: () => boolean
}

export interface VersionNotice {
  /** Versión desplegada, si es distinta de la del bundle; `null` si coinciden. */
  readonly deployed: Readonly<Ref<string | null>>
  /** Hay que mostrar el aviso: hay una versión nueva y no se ha cerrado. */
  readonly visible: ComputedRef<boolean>
  /** La versión que anuncia el servidor en el `hello` de cada conexión. */
  serverVersion: (version: unknown) => void
  /** Recarga la página para cargar el bundle nuevo. */
  reload: () => void
  /** Cierra el aviso de esta versión (vuelve a salir con la siguiente). */
  dismiss: () => void
  /**
   * No se ha podido cargar el código de la pantalla de `url`: carga esa
   * dirección de cero, con el bundle desplegado. Devuelve `false` si no lo
   * hace (sin red, o ya lo ha intentado con este bundle).
   */
  chunkLoadFailed: (url: string) => boolean
}

/**
 * Aviso de nueva versión, sin Vue en la interfaz: compara la versión del
 * servidor con la del bundle.
 *
 * - Es un estado, no un evento: cada reconexión trae el mismo `hello` (tras
 *   suplantar, al volver a una pestaña oculta, cada 10 minutos…) y el aviso no
 *   se repite ni se apila. Cerrado, no vuelve a salir hasta otra versión.
 * - Si el servidor vuelve a la versión del bundle (p. ej. una vuelta atrás),
 *   el aviso desaparece.
 * - Si la pestaña ya ha recargado por esa versión y el bundle sigue siendo
 *   otro (una caché intermedia, o una imagen construida sin la otra), no
 *   insiste: recargar otra vez no lo arreglaría.
 * - Con el bundle de `npm run dev` nunca avisa: Vite ya recarga solo.
 *
 * Además, una pestaña con el bundle anterior que navega a una pantalla que aún
 * no había abierto pide un fichero que ya no existe (llevan un hash en el
 * nombre). Entonces carga de cero la pantalla a la que iba (`chunkLoadFailed`,
 * desde el `onError` del router): no se pierde nada, porque ya se estaba
 * yendo de la actual. Como mucho una vez por bundle, y no sin red.
 */
export function createVersionNotice(options: VersionNoticeOptions): VersionNotice {
  const storage = options.storage ?? null
  const deployed = ref<string | null>(null)
  const dismissed = ref<string | null>(null)

  function rememberReload(version: string | null): void {
    try {
      if (version === null) storage?.removeItem(RELOADED_KEY)
      else storage?.setItem(RELOADED_KEY, version)
    } catch {
      // Sin sessionStorage (modo privado, bloqueado…): solo se pierde la protección contra bucles.
    }
  }

  function serverVersion(version: unknown): void {
    if (typeof version !== 'string' || !version || options.bundle === 'dev') return
    if (version === options.bundle) {
      deployed.value = null
      rememberReload(null)
      return
    }
    if (read(RELOADED_KEY) === version) return
    deployed.value = version
  }

  function reload(): void {
    if (deployed.value) rememberReload(deployed.value)
    ;(options.reload ?? (() => window.location.reload()))()
  }

  function dismiss(): void {
    dismissed.value = deployed.value
  }

  function read(key: string): string | null {
    try {
      return storage?.getItem(key) ?? null
    } catch {
      return null
    }
  }

  function chunkLoadFailed(url: string): boolean {
    if (!storage || !(options.online ?? (() => navigator.onLine))()) return false
    if (read(CHUNK_RELOADED_KEY) === options.bundle) return false
    try {
      storage.setItem(CHUNK_RELOADED_KEY, options.bundle)
    } catch {
      return false // sin dónde anotarlo, podría entrar en bucle
    }
    ;(options.navigate ?? ((to: string) => window.location.assign(to)))(url)
    return true
  }

  return {
    deployed: readonly(deployed),
    visible: computed(() => deployed.value !== null && deployed.value !== dismissed.value),
    serverVersion,
    reload,
    dismiss,
    chunkLoadFailed,
  }
}

function sessionStorageOrNull(): VersionStorage | null {
  try {
    return window.sessionStorage
  } catch {
    return null
  }
}

const notice = createVersionNotice({ bundle: BUNDLE_VERSION, storage: sessionStorageOrNull() })

/** El aviso de nueva versión de la pestaña (uno para toda la app). */
export function useNewVersion(): VersionNotice {
  return notice
}
