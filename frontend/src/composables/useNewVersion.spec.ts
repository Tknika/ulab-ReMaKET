import { describe, expect, it, vi } from 'vitest'
import { RELOADED_KEY, createVersionNotice } from '@/composables/useNewVersion'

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
