import { describe, expect, it, vi } from 'vitest'
import {
  CHUNK_RELOADED_KEY,
  RELOADED_KEY,
  createVersionNotice,
  isChunkLoadError,
} from '@/composables/useNewVersion'

function memoryStorage(): Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> & { data: Map<string, string> } {
  const data = new Map<string, string>()
  return {
    data,
    getItem: (k) => data.get(k) ?? null,
    setItem: (k, v) => void data.set(k, v),
    removeItem: (k) => void data.delete(k),
  }
}

function setup(bundle = 'aaa', storage = memoryStorage()) {
  const reload = vi.fn()
  return { notice: createVersionNotice({ bundle, storage, reload }), reload, storage }
}

describe('createVersionNotice', () => {
  it('no avisa mientras el servidor tiene la versión del bundle', () => {
    const { notice } = setup()
    notice.serverVersion('aaa')
    expect(notice.visible.value).toBe(false)
  })

  it('avisa cuando el servidor anuncia otra versión, y deja de avisar si vuelve a la del bundle', () => {
    const { notice } = setup()
    notice.serverVersion('bbb')
    expect(notice.visible.value).toBe(true)
    expect(notice.deployed.value).toBe('bbb')
    notice.serverVersion('aaa') // vuelta atrás
    expect(notice.visible.value).toBe(false)
  })

  it('ignora un hello sin versión y nunca avisa con el bundle de desarrollo', () => {
    const { notice } = setup()
    notice.serverVersion(undefined)
    notice.serverVersion('')
    notice.serverVersion(42)
    expect(notice.visible.value).toBe(false)
    const dev = setup('dev').notice
    dev.serverVersion('bbb')
    expect(dev.visible.value).toBe(false)
  })

  it('cerrado, no vuelve a salir con los hello de cada reconexión, pero sí con otra versión', () => {
    const { notice } = setup()
    notice.serverVersion('bbb')
    notice.dismiss()
    expect(notice.visible.value).toBe(false)
    // Reconexiones: cada 10 minutos, al suplantar, al volver a la pestaña…
    notice.serverVersion('bbb')
    notice.serverVersion('bbb')
    expect(notice.visible.value).toBe(false)
    notice.serverVersion('ccc')
    expect(notice.visible.value).toBe(true)
  })

  it('recarga la página y, si el bundle sigue sin ser el nuevo, no insiste', () => {
    const storage = memoryStorage()
    const first = setup('aaa', storage)
    first.notice.serverVersion('bbb')
    first.notice.reload()
    expect(first.reload).toHaveBeenCalledTimes(1)
    expect(storage.data.get(RELOADED_KEY)).toBe('bbb')

    // Tras recargar llega otra vez el bundle viejo (p. ej. una caché intermedia).
    const again = setup('aaa', storage)
    again.notice.serverVersion('bbb')
    expect(again.notice.visible.value).toBe(false)
    // Una versión posterior sí se avisa.
    again.notice.serverVersion('ccc')
    expect(again.notice.visible.value).toBe(true)
  })

  it('con el bundle nuevo ya cargado, olvida la recarga', () => {
    const storage = memoryStorage()
    storage.setItem(RELOADED_KEY, 'bbb')
    const { notice } = setup('bbb', storage)
    notice.serverVersion('bbb')
    expect(storage.data.has(RELOADED_KEY)).toBe(false)
  })

  it('funciona aunque sessionStorage no esté disponible', () => {
    const broken = {
      getItem: () => {
        throw new Error('bloqueado')
      },
      setItem: () => {
        throw new Error('bloqueado')
      },
      removeItem: () => {
        throw new Error('bloqueado')
      },
    }
    const reload = vi.fn()
    const notice = createVersionNotice({ bundle: 'aaa', storage: broken, reload })
    notice.serverVersion('bbb')
    expect(notice.visible.value).toBe(true)
    notice.reload()
    expect(reload).toHaveBeenCalled()
  })
})

describe('pantalla que no se encuentra tras un despliegue', () => {
  it.each([
    ['Failed to fetch dynamically imported module: /assets/ProfilePage-abc.js', true], // Chrome
    ['error loading dynamically imported module: /assets/ProfilePage-abc.js', true], // Firefox
    ['Importing a module script failed.', true], // Safari
    ['Unable to preload CSS for /assets/ProfilePage-abc.css', true], // Vite
    ['Request failed with status code 500', false],
  ])('reconoce «%s»: %s', (message, expected) => {
    expect(isChunkLoadError(new TypeError(message))).toBe(expected)
  })

  function chunkSetup(bundle = 'aaa', storage = memoryStorage(), online = true) {
    const navigate = vi.fn()
    const notice = createVersionNotice({ bundle, storage, navigate, online: () => online })
    return { notice, navigate, storage }
  }

  it('carga de cero la pantalla de destino, una sola vez por bundle', () => {
    const storage = memoryStorage()
    const first = chunkSetup('aaa', storage)
    expect(first.notice.chunkLoadFailed('/es/profile')).toBe(true)
    expect(first.navigate).toHaveBeenCalledWith('/es/profile')
    expect(storage.data.get(CHUNK_RELOADED_KEY)).toBe('aaa')

    // Si con ese mismo bundle vuelve a fallar, el fichero falta de verdad: no insiste.
    const again = chunkSetup('aaa', storage)
    expect(again.notice.chunkLoadFailed('/es/profile')).toBe(false)
    expect(again.navigate).not.toHaveBeenCalled()

    // Con el bundle nuevo, otro despliegue posterior vuelve a poder recargar.
    const next = chunkSetup('bbb', storage)
    expect(next.notice.chunkLoadFailed('/es/profile')).toBe(true)
  })

  it('sin red o sin sessionStorage no recarga', () => {
    expect(chunkSetup('aaa', memoryStorage(), false).notice.chunkLoadFailed('/es/profile')).toBe(false)
    const navigate = vi.fn()
    const notice = createVersionNotice({ bundle: 'aaa', storage: null, navigate, online: () => true })
    expect(notice.chunkLoadFailed('/es/profile')).toBe(false)
    expect(navigate).not.toHaveBeenCalled()
  })
})
