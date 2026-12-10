import { computed } from 'vue'
import { useAuth } from '@/composables/useAuth'
import { useLocale } from '@/composables/useLocale'
import type { Role } from '@/types'

/** Enlace de navegación de la cabecera. */
export interface NavLink {
  to: string
  label: string
}

/** Tarjeta del panel de control. */
export interface DashboardCard {
  to: string
  title: string
  description: string
}

interface NavEntry {
  /** Ruta sin el prefijo de idioma. */
  path: string
  /** Roles que ven la entrada. */
  roles: Role[]
  /** Clave i18n para el enlace de la cabecera (si aparece en ella). */
  navLabel?: string
  /** Claves i18n para la tarjeta del panel (si aparece en él). */
  card?: { title: string; description: string }
}

const ALL_ROLES: Role[] = ['ADMIN', 'TEACHER', 'STUDENT']

/**
 * Matriz única de navegación por rol.
 *
 * Es la fuente de verdad compartida por `SiteHeader` (enlaces) y
 * `DashboardPage` (tarjetas), evitando mantener dos listas en paralelo.
 */
export const NAV_ENTRIES: NavEntry[] = [
  {
    path: 'dashboard',
    roles: ['TEACHER', 'STUDENT'],
    navLabel: 'nav.dashboard',
  },
  {
    path: 'mockups',
    roles: ['TEACHER', 'STUDENT'],
    navLabel: 'nav.mockups',
    card: {
      title: 'dashboard.explore_mockups',
      description: 'dashboard.explore_mockups_desc',
    },
  },
  {
    path: 'reservations',
    roles: ['TEACHER', 'STUDENT'],
    navLabel: 'nav.reservations',
    card: {
      title: 'dashboard.my_reservations',
      description: 'dashboard.my_reservations_desc',
    },
  },
  {
    path: 'teacher/mockups',
    roles: ['TEACHER'],
    navLabel: 'nav.teacher_mockups',
    card: {
      title: 'dashboard.manage_mockups',
      description: 'dashboard.manage_mockups_desc',
    },
  },
  {
    path: 'teacher/reservations',
    roles: ['TEACHER'],
    navLabel: 'nav.teacher_reservations',
    card: {
      title: 'dashboard.center_reservations',
      description: 'dashboard.center_reservations_desc',
    },
  },
  {
    path: 'teacher/gateways',
    roles: ['TEACHER'],
    navLabel: 'nav.teacher_gateways',
    card: {
      title: 'dashboard.center_gateways',
      description: 'dashboard.center_gateways_desc',
    },
  },
  {
    path: 'students',
    roles: ['TEACHER'],
    navLabel: 'nav.students',
    card: {
      title: 'dashboard.manage_students',
      description: 'dashboard.manage_students_desc',
    },
  },
  {
    path: 'admin',
    roles: ['ADMIN'],
    card: {
      title: 'dashboard.admin_panel',
      description: 'dashboard.admin_panel_desc',
    },
  },
  {
    path: 'admin/centers',
    roles: ['ADMIN'],
    navLabel: 'nav.centers',
  },
  {
    path: 'admin/users',
    roles: ['ADMIN'],
    navLabel: 'nav.users',
  },
  {
    path: 'admin/mockups',
    roles: ['ADMIN'],
    navLabel: 'nav.mockups_admin',
  },
  {
    path: 'admin/gateways',
    roles: ['ADMIN'],
    navLabel: 'nav.gateways',
  },
  {
    path: 'admin/statistics',
    roles: ['ADMIN'],
    navLabel: 'nav.statistics',
  },
  {
    path: 'profile',
    roles: ALL_ROLES,
    card: {
      title: 'profile.title',
      description: 'dashboard.profile_desc',
    },
  },
]

/** Enlaces de cabecera visibles para un rol (función pura, testeable). */
export function navLinksForRole(role: Role | null, locale: string): NavLink[] {
  if (role === null) return []
  return NAV_ENTRIES.filter(
    (entry) => entry.navLabel && entry.roles.includes(role),
  ).map((entry) => ({
    to: `/${locale}/${entry.path}`,
    label: entry.navLabel as string,
  }))
}

/** Tarjetas del panel visibles para un rol (función pura, testeable). */
export function dashboardCardsForRole(
  role: Role | null,
  locale: string,
): DashboardCard[] {
  if (role === null) return []
  return NAV_ENTRIES.filter((entry) => entry.card && entry.roles.includes(role)).map(
    (entry) => ({
      to: `/${locale}/${entry.path}`,
      title: entry.card!.title,
      description: entry.card!.description,
    }),
  )
}

/**
 * Navegación derivada del rol del usuario autenticado.
 *
 * Uso:
 *   const { navLinks, dashboardCards } = useNavigation()
 */
export function useNavigation() {
  const { user } = useAuth()
  const { currentLocale } = useLocale()

  const role = computed<Role | null>(() => user.value?.role ?? null)

  const navLinks = computed(() => navLinksForRole(role.value, currentLocale.value))
  const dashboardCards = computed(() =>
    dashboardCardsForRole(role.value, currentLocale.value),
  )

  return { role, navLinks, dashboardCards }
}
