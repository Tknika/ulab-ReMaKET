import { describe, expect, it } from 'vitest'
import { resolveNavigation, type GuardRoute } from '@/router/guards'
import type { Role } from '@/types'

function route(
  meta: GuardRoute['meta'],
  locale = 'es',
): GuardRoute {
  return { meta, params: { locale } }
}

describe('resolveNavigation — rutas públicas', () => {
  it('permite una ruta sin requiresAuth ni roles', () => {
    expect(resolveNavigation(route({}), { hasToken: false, role: null })).toBeUndefined()
  })

  it('permite una ruta pública aunque no haya token', () => {
    expect(
      resolveNavigation(route({}), { hasToken: false, role: null }),
    ).toBeUndefined()
  })
})

describe('resolveNavigation — requiresAuth', () => {
  it('redirige al login sin token', () => {
    expect(
      resolveNavigation(route({ requiresAuth: true }), {
        hasToken: false,
        role: null,
      }),
    ).toBe('/es/login')
  })

  it('respeta el idioma de la ruta al redirigir', () => {
    expect(
      resolveNavigation(route({ requiresAuth: true }, 'eu'), {
        hasToken: false,
        role: null,
      }),
    ).toBe('/eu/login')
  })

  it('permite el acceso con token', () => {
    expect(
      resolveNavigation(route({ requiresAuth: true }), {
        hasToken: true,
        role: 'STUDENT',
      }),
    ).toBeUndefined()
  })

  it('usa es como idioma por defecto si falta el parámetro', () => {
    const to: GuardRoute = { meta: { requiresAuth: true }, params: {} }
    expect(resolveNavigation(to, { hasToken: false, role: null })).toBe('/es/login')
  })
})

describe('resolveNavigation — meta.roles', () => {
  it('permite el acceso si el rol está autorizado', () => {
    expect(
      resolveNavigation(route({ roles: ['TEACHER'] }), {
        hasToken: true,
        role: 'TEACHER',
      }),
    ).toBeUndefined()
  })

  it('redirige al dashboard si el rol no está autorizado', () => {
    expect(
      resolveNavigation(route({ roles: ['ADMIN'] }), {
        hasToken: true,
        role: 'STUDENT',
      }),
    ).toBe('/es/dashboard')
  })

  it('redirige al dashboard si no hay rol resuelto', () => {
    expect(
      resolveNavigation(route({ roles: ['ADMIN'] }), {
        hasToken: true,
        role: null,
      }),
    ).toBe('/es/dashboard')
  })

  it('respeta el idioma al redirigir por rol', () => {
    expect(
      resolveNavigation(route({ roles: ['ADMIN'] }, 'en'), {
        hasToken: true,
        role: 'STUDENT',
      }),
    ).toBe('/en/dashboard')
  })

  it('permite cualquiera de los roles listados', () => {
    const to = route({ roles: ['ADMIN', 'TEACHER'] })
    expect(resolveNavigation(to, { hasToken: true, role: 'ADMIN' })).toBeUndefined()
    expect(resolveNavigation(to, { hasToken: true, role: 'TEACHER' })).toBeUndefined()
    expect(resolveNavigation(to, { hasToken: true, role: 'STUDENT' })).toBe(
      '/es/dashboard',
    )
  })

  it('ignora una lista de roles vacía', () => {
    expect(
      resolveNavigation(route({ roles: [] }), { hasToken: true, role: 'STUDENT' }),
    ).toBeUndefined()
  })

  it('el token no basta si el rol no está autorizado', () => {
    expect(
      resolveNavigation(route({ requiresAuth: true, roles: ['ADMIN'] }), {
        hasToken: true,
        role: 'STUDENT',
      }),
    ).toBe('/es/dashboard')
  })

  it('sin token tiene prioridad el login sobre el dashboard', () => {
    expect(
      resolveNavigation(route({ requiresAuth: true, roles: ['ADMIN'] }), {
        hasToken: false,
        role: null,
      }),
    ).toBe('/es/login')
  })

  it('cubre la matriz completa de roles por ruta protegida', () => {
    const cases: Array<{ roles: Role[]; allowed: Role; denied: Role }> = [
      { roles: ['TEACHER'], allowed: 'TEACHER', denied: 'STUDENT' },
      { roles: ['ADMIN'], allowed: 'ADMIN', denied: 'TEACHER' },
    ]
    for (const c of cases) {
      expect(
        resolveNavigation(route({ roles: c.roles }), {
          hasToken: true,
          role: c.allowed,
        }),
      ).toBeUndefined()
      expect(
        resolveNavigation(route({ roles: c.roles }), {
          hasToken: true,
          role: c.denied,
        }),
      ).toBe('/es/dashboard')
    }
  })
})
