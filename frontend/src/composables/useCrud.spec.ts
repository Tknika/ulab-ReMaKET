import { describe, expect, it, vi } from 'vitest'
import { useCrud } from '@/composables/useCrud'

interface Item {
  id: string
  name: string
}

interface ItemInput {
  name: string
}

function makeCrud(overrides: Partial<Parameters<typeof useCrud<Item, ItemInput>>[0]> = {}) {
  const list = vi.fn(async (): Promise<Item[]> => [{ id: '1', name: 'Uno' }])
  const create = vi.fn(async (_dto: ItemInput) => undefined)
  const update = vi.fn(async (_id: string, _dto: ItemInput) => undefined)
  const remove = vi.fn(async (_id: string) => undefined)

  const crud = useCrud<Item, ItemInput>({
    list,
    create,
    update,
    remove,
    messages: { created: 'Creado', updated: 'Actualizado', deleted: 'Eliminado' },
    fallbackError: 'Error genérico',
    ...overrides,
  })

  return { crud, list, create, update, remove }
}

describe('useCrud', () => {
  it('empieza con estado vacío', () => {
    const { crud } = makeCrud()
    expect(crud.items.value).toEqual([])
    expect(crud.loading.value).toBe(false)
    expect(crud.saving.value).toBe(false)
    expect(crud.error.value).toBeNull()
    expect(crud.success.value).toBeNull()
  })

  it('load rellena items y apaga loading', async () => {
    const { crud, list } = makeCrud()
    await crud.load()
    expect(list).toHaveBeenCalledOnce()
    expect(crud.items.value).toEqual([{ id: '1', name: 'Uno' }])
    expect(crud.loading.value).toBe(false)
  })

  it('load captura el error de la API', async () => {
    const { crud } = makeCrud({
      list: vi.fn(async () => {
        throw { response: { data: { detail: 'Fallo al listar' } } }
      }),
    })
    await crud.load()
    expect(crud.error.value).toBe('Fallo al listar')
    expect(crud.loading.value).toBe(false)
  })

  it('save sin id crea y recarga', async () => {
    const { crud, create, list } = makeCrud()
    const ok = await crud.save(null, { name: 'Nuevo' })
    expect(ok).toBe(true)
    expect(create).toHaveBeenCalledWith({ name: 'Nuevo' })
    expect(list).toHaveBeenCalledOnce()
    expect(crud.success.value).toBe('Creado')
  })

  it('save con id actualiza y recarga', async () => {
    const { crud, update, list } = makeCrud()
    const ok = await crud.save('1', { name: 'Editado' })
    expect(ok).toBe(true)
    expect(update).toHaveBeenCalledWith('1', { name: 'Editado' })
    expect(list).toHaveBeenCalledOnce()
    expect(crud.success.value).toBe('Actualizado')
  })

  it('save devuelve false y guarda el error si falla', async () => {
    const { crud } = makeCrud({
      create: vi.fn(async () => {
        throw { response: { data: { detail: 'Email duplicado' } } }
      }),
    })
    const ok = await crud.save(null, { name: 'X' })
    expect(ok).toBe(false)
    expect(crud.error.value).toBe('Email duplicado')
    expect(crud.saving.value).toBe(false)
  })

  it('destroy elimina y recarga', async () => {
    const { crud, remove, list } = makeCrud()
    const ok = await crud.destroy('1')
    expect(ok).toBe(true)
    expect(remove).toHaveBeenCalledWith('1')
    expect(list).toHaveBeenCalledOnce()
    expect(crud.success.value).toBe('Eliminado')
  })

  it('destroy no elimina si confirmDelete devuelve false', async () => {
    const { crud, remove } = makeCrud({ confirmDelete: () => false })
    const ok = await crud.destroy('1')
    expect(ok).toBe(false)
    expect(remove).not.toHaveBeenCalled()
  })

  it('destroy elimina si confirmDelete devuelve true', async () => {
    const { crud, remove } = makeCrud({ confirmDelete: () => true })
    const ok = await crud.destroy('1')
    expect(ok).toBe(true)
    expect(remove).toHaveBeenCalledWith('1')
  })

  it('destroy captura el error de la API', async () => {
    const { crud } = makeCrud({
      remove: vi.fn(async () => {
        throw new Error('No se pudo borrar')
      }),
    })
    const ok = await crud.destroy('1')
    expect(ok).toBe(false)
    expect(crud.error.value).toBe('No se pudo borrar')
  })

  it('clearMessages limpia error y success', async () => {
    const { crud } = makeCrud()
    await crud.save(null, { name: 'X' })
    expect(crud.success.value).toBe('Creado')
    crud.clearMessages()
    expect(crud.success.value).toBeNull()
    expect(crud.error.value).toBeNull()
  })

  it('save limpia el error previo antes de ejecutar', async () => {
    const { crud } = makeCrud({
      create: vi
        .fn()
        .mockRejectedValueOnce({ response: { data: { detail: 'primero' } } })
        .mockResolvedValueOnce(undefined),
    })
    await crud.save(null, { name: 'X' })
    expect(crud.error.value).toBe('primero')
    await crud.save(null, { name: 'Y' })
    expect(crud.error.value).toBeNull()
  })
})
