import { describe, expect, it } from 'vitest'
import {
  NAV_ENTRIES,
  dashboardCardsForRole,
  navLinksForRole,
} from '@/composables/useNavigation'
import type { Role } from '@/types'

const ALL_ROLES: Role[] = ['ADMIN', 'TEACHER', 'STUDENT']

describe('NAV_ENTRIES', () => {
  it('no está vacía', () => {
    expect(NAV_ENTRIES.length).toBeGreaterThan(0)
  })

  it('cada entrada declara al menos un rol', () => {
    for (const entry of NAV_ENTRIES) {
      expect(entry.roles.length).toBeGreaterThan(0)
    }
  })

  it('solo usa roles válidos', () => {
    for (const entry of NAV_ENTRIES) {
      for (const role of entry.roles) {
        expect(ALL_ROLES).toContain(role)
      }
    }
  })

  it('no tiene rutas duplicadas', () => {
    const paths = NAV_ENTRIES.map((e) => e.path)
    expect(new Set(paths).size).toBe(paths.length)
  })

  it('cada entrada tiene navLabel o card', () => {
    for (const entry of NAV_ENTRIES) {
      expect(Boolean(entry.navLabel) || Boolean(entry.card)).toBe(true)
    }
  })

  it('las tarjetas declaran título y descripción', () => {
    for (const entry of NAV_ENTRIES) {
      if (entry.card) {
        expect(entry.card.title).toBeTruthy()
        expect(entry.card.description).toBeTruthy()
      }
    }
  })
})

describe('navLinksForRole', () => {
  it('devuelve vacío sin rol', () => {
    expect(navLinksForRole(null, 'es')).toEqual([])
  })

  it('prefija las rutas con el idioma', () => {
    const links = navLinksForRole('STUDENT', 'eu')
    expect(links.length).toBeGreaterThan(0)
    for (const link of links) {
      expect(link.to.startsWith('/eu/')).toBe(true)
    }
  })

  it('el alumno ve dashboard, maquetas y reservas', () => {
    const paths = navLinksForRole('STUDENT', 'es').map((l) => l.to)
    expect(paths).toContain('/es/dashboard')
    expect(paths).toContain('/es/mockups')
    expect(paths).toContain('/es/reservations')
  })

  it('el alumno no ve enlaces de profesor ni de admin', () => {
    const paths = navLinksForRole('STUDENT', 'es').map((l) => l.to)
    expect(paths).not.toContain('/es/students')
    expect(paths).not.toContain('/es/teacher/mockups')
    expect(paths).not.toContain('/es/admin/users')
  })

  it('el profesor ve sus enlaces de gestión', () => {
    const paths = navLinksForRole('TEACHER', 'es').map((l) => l.to)
    expect(paths).toContain('/es/mockups')
    expect(paths).toContain('/es/students')
    expect(paths).toContain('/es/teacher/reservations')
  })

  it('el profesor no tiene «Mis maquetas» ni «Gateways»: están en Maquetas', () => {
    const paths = navLinksForRole('TEACHER', 'es').map((l) => l.to)
    expect(paths).not.toContain('/es/teacher/mockups')
    expect(paths).not.toContain('/es/teacher/gateways')
  })

  it('el profesor no ve enlaces de admin', () => {
    const paths = navLinksForRole('TEACHER', 'es').map((l) => l.to)
    expect(paths).not.toContain('/es/admin/users')
    expect(paths).not.toContain('/es/admin/centers')
  })

  it('el admin ve sus enlaces de administración', () => {
    const paths = navLinksForRole('ADMIN', 'es').map((l) => l.to)
    expect(paths).toContain('/es/admin/centers')
    expect(paths).toContain('/es/admin/users')
    expect(paths).toContain('/es/admin/statistics')
  })

  it('el admin no ve enlaces de profesor', () => {
    const paths = navLinksForRole('ADMIN', 'es').map((l) => l.to)
    expect(paths).not.toContain('/es/teacher/mockups')
    expect(paths).not.toContain('/es/students')
  })

  it('solo incluye entradas con navLabel', () => {
    const links = navLinksForRole('ADMIN', 'es')
    const expected = NAV_ENTRIES.filter(
      (e) => e.navLabel && e.roles.includes('ADMIN'),
    ).length
    expect(links).toHaveLength(expected)
  })

  it('cada enlace tiene etiqueta i18n', () => {
    for (const role of ALL_ROLES) {
      for (const link of navLinksForRole(role, 'es')) {
        expect(link.label).toBeTruthy()
      }
    }
  })
})

describe('dashboardCardsForRole', () => {
  it('devuelve vacío sin rol', () => {
    expect(dashboardCardsForRole(null, 'es')).toEqual([])
  })

  it('prefija las rutas con el idioma', () => {
    for (const card of dashboardCardsForRole('TEACHER', 'en')) {
      expect(card.to.startsWith('/en/')).toBe(true)
    }
  })

  it('el alumno ve las tarjetas de explorar y reservas', () => {
    const paths = dashboardCardsForRole('STUDENT', 'es').map((c) => c.to)
    expect(paths).toContain('/es/mockups')
    expect(paths).toContain('/es/reservations')
  })

  it('el alumno no ve tarjetas de gestión', () => {
    const paths = dashboardCardsForRole('STUDENT', 'es').map((c) => c.to)
    expect(paths).not.toContain('/es/teacher/mockups')
    expect(paths).not.toContain('/es/admin')
  })

  it('el profesor ve las tarjetas de gestión', () => {
    const paths = dashboardCardsForRole('TEACHER', 'es').map((c) => c.to)
    expect(paths).toContain('/es/mockups')
    expect(paths).toContain('/es/students')
  })

  it('el profesor ya no tiene tarjetas de «Mis maquetas» ni de «Gateways»', () => {
    const paths = dashboardCardsForRole('TEACHER', 'es').map((c) => c.to)
    expect(paths).not.toContain('/es/teacher/mockups')
    expect(paths).not.toContain('/es/teacher/gateways')
  })

  it('el admin ve la tarjeta del panel de administración', () => {
    const paths = dashboardCardsForRole('ADMIN', 'es').map((c) => c.to)
    expect(paths).toContain('/es/admin')
  })

  it('todos los roles ven la tarjeta de perfil', () => {
    for (const role of ALL_ROLES) {
      const paths = dashboardCardsForRole(role, 'es').map((c) => c.to)
      expect(paths).toContain('/es/profile')
    }
  })

  it('solo incluye entradas con card', () => {
    const cards = dashboardCardsForRole('TEACHER', 'es')
    const expected = NAV_ENTRIES.filter(
      (e) => e.card && e.roles.includes('TEACHER'),
    ).length
    expect(cards).toHaveLength(expected)
  })

  it('cada tarjeta tiene título y descripción', () => {
    for (const role of ALL_ROLES) {
      for (const card of dashboardCardsForRole(role, 'es')) {
        expect(card.title).toBeTruthy()
        expect(card.description).toBeTruthy()
      }
    }
  })
})

describe('coherencia entre cabecera y panel', () => {
  it('los enlaces de cabecera son un subconjunto de las rutas de la matriz', () => {
    const matrixPaths = new Set(NAV_ENTRIES.map((e) => `/${'es'}/${e.path}`))
    for (const role of ALL_ROLES) {
      for (const link of navLinksForRole(role, 'es')) {
        expect(matrixPaths.has(link.to)).toBe(true)
      }
    }
  })

  it('las tarjetas son un subconjunto de las rutas de la matriz', () => {
    const matrixPaths = new Set(NAV_ENTRIES.map((e) => `/${'es'}/${e.path}`))
    for (const role of ALL_ROLES) {
      for (const card of dashboardCardsForRole(role, 'es')) {
        expect(matrixPaths.has(card.to)).toBe(true)
      }
    }
  })
})
