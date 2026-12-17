import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { getAuthToken } from '@/utils/auth'
import { useAuth } from '@/composables/useAuth'
import { isChunkLoadError, useNewVersion } from '@/composables/useNewVersion'
import { resolveNavigation } from '@/router/guards'
import type { Role } from '@/types'

const routes: RouteRecordRaw[] = [
  // Public routes (no layout)
  { path: '/:locale', component: () => import('@/pages/HomePage.vue') },
  { path: '/:locale/login', component: () => import('@/pages/LoginPage.vue') },
  { path: '/:locale/reset-password', component: () => import('@/pages/ResetPasswordPage.vue') },

  // Protected routes (within MainLayout)
  {
    path: '/:locale',
    component: () => import('@/layouts/MainLayout.vue'),
    meta: { requiresAuth: true },
    children: [
      { path: 'dashboard', component: () => import('@/pages/DashboardPage.vue') },
      { path: 'profile', component: () => import('@/pages/ProfilePage.vue') },
      { path: 'mockups', component: () => import('@/pages/MockupsPage.vue') },
      { path: 'mockups/:slug', component: () => import('@/pages/MockupDetailPage.vue') },
      { path: 'reservations', component: () => import('@/pages/ReservationsPage.vue') },
      // TEACHER
      {
        path: 'students',
        component: () => import('@/pages/StudentsPage.vue'),
        meta: { roles: ['TEACHER'] },
      },
      {
        path: 'teacher/mockups',
        component: () => import('@/pages/TeacherMockupsPage.vue'),
        meta: { roles: ['TEACHER'] },
      },
      {
        path: 'teacher/mockups/new',
        component: () => import('@/pages/TeacherMockupFormPage.vue'),
        meta: { roles: ['TEACHER'] },
      },
      {
        path: 'teacher/mockups/:mockupId/edit',
        component: () => import('@/pages/TeacherMockupFormPage.vue'),
        meta: { roles: ['TEACHER'] },
      },
      {
        path: 'teacher/mockups/:mockupId/slots',
        component: () => import('@/pages/TeacherMockupSlotsPage.vue'),
        meta: { roles: ['TEACHER'] },
      },
      // Antigua pantalla de las reservas del centro: ahora es la pestaña por
      // defecto de Reservas. Se mantiene para no romper marcadores.
      {
        path: 'teacher/reservations',
        // Sin la query de la URL antigua (vue-router la conservaría): siempre «Del centro».
        redirect: (to) => ({ path: `/${to.params.locale as string}/reservations`, query: {} }),
      },
      {
        path: 'teacher/gateways',
        component: () => import('@/pages/TeacherGatewaysPage.vue'),
        meta: { roles: ['TEACHER'] },
      },
      // ADMIN
      {
        path: 'admin',
        component: () => import('@/pages/admin/AdminPage.vue'),
        meta: { roles: ['ADMIN'] },
      },
      {
        path: 'admin/centers',
        component: () => import('@/pages/admin/CentersPage.vue'),
        meta: { roles: ['ADMIN'] },
      },
      {
        path: 'admin/users',
        component: () => import('@/pages/admin/UsersPage.vue'),
        meta: { roles: ['ADMIN'] },
      },
      {
        path: 'admin/mockups',
        component: () => import('@/pages/admin/MockupsPage.vue'),
        meta: { roles: ['ADMIN'] },
      },
      {
        path: 'admin/gateways',
        component: () => import('@/pages/admin/GatewaysPage.vue'),
        meta: { roles: ['ADMIN'] },
      },
      {
        path: 'admin/backups',
        component: () => import('@/pages/admin/BackupsPage.vue'),
        meta: { roles: ['ADMIN'] },
      },
      {
        path: 'admin/impersonations',
        component: () => import('@/pages/admin/ImpersonationsPage.vue'),
        meta: { roles: ['ADMIN'] },
      },
      {
        path: 'admin/statistics',
        component: () => import('@/pages/admin/StatisticsPage.vue'),
        meta: { roles: ['ADMIN'] },
      },
    ],
  },

  // Root redirect
  { path: '/', redirect: '/es' },
  // 404 fallback
  { path: '/:pathMatch(.*)*', redirect: '/es' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

/**
 * Guard de navegación.
 *
 * 1. Exige token para las rutas con `requiresAuth`.
 * 2. Si la ruta declara `meta.roles`, resuelve el usuario (una sola vez) y
 *    redirige al dashboard si su rol no está autorizado.
 *
 * La política vive en `resolveNavigation` (función pura y testeable).
 */
router.beforeEach(async (to) => {
  const allowedRoles = to.meta.roles as Role[] | undefined

  // Solo resolvemos el usuario si la ruta realmente lo necesita.
  let role: Role | null = null
  if (allowedRoles && allowedRoles.length > 0) {
    const { user, fetchMe } = useAuth()
    if (!user.value) {
      await fetchMe()
    }
    role = user.value?.role ?? null
  }

  return resolveNavigation(
    { meta: to.meta, params: to.params },
    { hasToken: getAuthToken() !== null, role },
  )
})

// Tras un despliegue, una pestaña con el bundle anterior no encuentra el código
// de las pantallas que aún no había abierto: carga de cero la de destino (ver
// useNewVersion).
router.onError((error, to) => {
  if (isChunkLoadError(error)) useNewVersion().chunkLoadFailed(to.fullPath)
})

export default router
