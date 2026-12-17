import { describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

// Pantallas vacías: aquí solo importa adónde lleva cada URL.
const Empty = defineComponent({ render: () => h('div') })
vi.mock('@/layouts/MainLayout.vue', () => ({ default: Empty }))
vi.mock('@/pages/ReservationsPage.vue', () => ({ default: Empty }))
vi.mock('@/utils/auth', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/utils/auth')>()),
  getAuthToken: () => 'token',
}))

import router from '@/router'

describe('router: URL antiguas', () => {
  it.each([
    ['es', ''],
    ['eu', ''],
    ['en', ''],
    ['es', '?tab=mine'],
  ])(
    '/%s/teacher/reservations%s lleva a Reservas, que abre «Del centro»',
    async (locale, query) => {
      await router.push(`/${locale}/teacher/reservations${query}`)
      expect(router.currentRoute.value.path).toBe(`/${locale}/reservations`)
      expect(router.currentRoute.value.query.tab).toBeUndefined()
    },
  )
})
