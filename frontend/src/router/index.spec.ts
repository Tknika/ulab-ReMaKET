import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { routes } from '@/router/index'

// Las rutas de la aplicación sin el guard de sesión: solo se comprueba adónde llevan.
function appRouter() {
  return createRouter({ history: createMemoryHistory(), routes })
}

describe('rutas antiguas', () => {
  it.each(['eu', 'es', 'en'])('/%s/teacher/mockups (antes «Mis maquetas») lleva a Maquetas', async (locale) => {
    const router = appRouter()
    await router.push(`/${locale}/teacher/mockups`)
    expect(router.currentRoute.value.path).toBe(`/${locale}/mockups`)
  })

  it('crear, editar y franjas siguen en /teacher/mockups/…', () => {
    const router = appRouter()
    for (const path of ['/es/teacher/mockups/new', '/es/teacher/mockups/m1/edit', '/es/teacher/mockups/m1/slots']) {
      const resolved = router.resolve(path)
      expect(resolved.path).toBe(path)
      expect(resolved.matched.at(-1)?.redirect).toBeUndefined()
      expect(resolved.meta.roles).toEqual(['TEACHER'])
    }
  })
})
