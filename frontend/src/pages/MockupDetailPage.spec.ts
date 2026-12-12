import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { createTestI18n } from '@/test-utils/i18n'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'
import MockupDetailPage from '@/pages/MockupDetailPage.vue'

const getPublicMockup = vi.fn()

vi.mock('@/api/mockups', () => ({
  getPublicMockup: (...a: unknown[]) => getPublicMockup(...a),
  getTeachingResources: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/composables/useAuth', async () => {
  const { ref } = await import('vue')
  return {
    useAuth: () => ({
      isAuthenticated: ref(true),
      isStudent: ref(true),
      isTeacher: ref(false),
      user: ref({ id: 'u1', training_center_id: 'c1' }),
    }),
  }
})

const detail = {
  id: 'm1',
  slug: 'plc',
  translations: [{ language: 'ES', name: 'PLC', short_description: 's', description: 'd' }],
  training_center_name: 'Centro',
  images: [],
  materials: [],
  practices: [],
  examples: [],
  availability_slots: [],
}

let query = createTestQuery()

async function mountPage() {
  query = createTestQuery()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:locale/mockups/:slug', component: MockupDetailPage }],
  })
  await router.push('/es/mockups/plc')
  await router.isReady()
  return mount(MockupDetailPage, { global: { plugins: [router, createTestI18n(), query.plugin] } })
}

describe('MockupDetailPage', () => {
  beforeEach(() => getPublicMockup.mockReset().mockResolvedValue(structuredClone(detail)))
  afterEach(() => vi.clearAllMocks())

  it('el calendario se recarga cuando cambian las franjas de esta maqueta, no de otras', async () => {
    const wrapper = await mountPage()
    await flushPromises()
    expect(wrapper.text()).toContain('PLC')
    expect(getPublicMockup).toHaveBeenCalledWith('plc')

    await applyServerEvent(query.client, { type: 'slots.changed', mockup_id: 'otra' })
    await flushPromises()
    expect(getPublicMockup).toHaveBeenCalledTimes(1)

    await applyServerEvent(query.client, { type: 'slots.changed', mockup_id: 'm1' })
    await flushPromises()
    expect(getPublicMockup).toHaveBeenCalledTimes(2)
  })
})
