import type { Role } from '@/types'

/** Datos mínimos de la ruta que el guard necesita. */
export interface GuardRoute {
  meta: {
    requiresAuth?: boolean
    roles?: Role[]
  }
  params: Record<string, unknown>
}

/** Estado de autenticación que el guard consulta. */
export interface GuardAuthState {
  hasToken: boolean
  role: Role | null
}

/**
 * Decide la redirección de una navegación (o `undefined` si se permite).
 *
 * Es una función pura para poder testear la política de acceso sin montar
 * el router ni depender de la red.
 *
 * Reglas:
 *  1. Las rutas con `requiresAuth` exigen token → si no, van al login.
 *  2. Las rutas con `meta.roles` exigen que el rol esté autorizado →
 *     si no, van al dashboard.
 */
export function resolveNavigation(
  to: GuardRoute,
  auth: GuardAuthState,
): string | undefined {
  const locale = (to.params.locale as string) ?? 'es'

  if (to.meta.requiresAuth && !auth.hasToken) {
    return `/${locale}/login`
  }

  const allowedRoles = to.meta.roles
  if (!allowedRoles || allowedRoles.length === 0) return undefined

  if (!auth.role || !allowedRoles.includes(auth.role)) {
    return `/${locale}/dashboard`
  }

  return undefined
}
