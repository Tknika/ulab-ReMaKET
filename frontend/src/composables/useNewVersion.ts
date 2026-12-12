import { computed, readonly, ref, type ComputedRef, type Ref } from 'vue'

/**
 * Versión de este bundle: el commit con el que se construyó, el mismo que la
 * imagen de la API (build arg `REMAKET_VERSION`). Con `npm run dev` y en los
 * tests, "dev".
 */
export const BUNDLE_VERSION: string = import.meta.env.VITE_APP_VERSION || 'dev'

/** Versión del servidor por la que esta pestaña ya ha recargado (`sessionStorage`). */
export const RELOADED_KEY = 'remaket.reloadedForVersion'

type VersionStorage = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>

export interface VersionNoticeOptions {
  /** Versión del bundle que se está ejecutando. */
  bundle: string
  /** Dónde recordar que la pestaña ya ha recargado (por pestaña: `sessionStorage`). */
  storage?: VersionStorage | null
  reload?: () => void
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
 */
export function createVersionNotice(options: VersionNoticeOptions): VersionNotice {
  const storage = options.storage ?? null
  const deployed = ref<string | null>(null)
  const dismissed = ref<string | null>(null)

  function reloadedFor(): string | null {
    try {
      return storage?.getItem(RELOADED_KEY) ?? null
    } catch {
      return null
    }
  }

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
    if (reloadedFor() === version) return
    deployed.value = version
  }

  function reload(): void {
    if (deployed.value) rememberReload(deployed.value)
    ;(options.reload ?? (() => window.location.reload()))()
  }

  function dismiss(): void {
    dismissed.value = deployed.value
  }

  return {
    deployed: readonly(deployed),
    visible: computed(() => deployed.value !== null && deployed.value !== dismissed.value),
    serverVersion,
    reload,
    dismiss,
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
