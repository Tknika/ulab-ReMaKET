import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { createTestI18n } from '@/test-utils/i18n'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'
import TeacherMockupSlotsPage from '@/pages/TeacherMockupSlotsPage.vue'

const getManagedMockup = vi.fn()

vi.mock('@/api/mockups', () => ({
  getManagedMockup: (...a: unknown[]) => getManagedMockup(...a),
  createSlot: vi.fn(),
  batchCreateSlots: vi.fn(),
  cancelSlot: vi.fn(),
  bulkCancelSlots: vi.fn(),
}))
vi.mock('@/api/trainingCenters', () => ({ getPublicCenters: vi.fn().mockResolvedValue([]) }))

const detail = {
  id: 'm1',
  slug: 'plc',
  translations: [{ language: 'ES', name: 'PLC', short_description: 's', description: 'd' }],
  availability_slots: [],
}

let query = createTestQuery()

async function mountPage() {
  query = createTestQuery()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:locale/teacher/mockups/:mockupId/slots', component: TeacherMockupSlotsPage }],
  })
  await router.push('/es/teacher/mockups/m1/slots')
  await router.isReady()
  return mount(TeacherMockupSlotsPage, { global: { plugins: [router, createTestI18n(), query.plugin] } })
}

describe('TeacherMockupSlotsPage', () => {
  beforeEach(() => getManagedMockup.mockReset().mockResolvedValue(structuredClone(detail)))
  afterEach(() => vi.clearAllMocks())

  it('las franjas se recargan cuando cambian las de esta maqueta', async () => {
    await mountPage()
    await flushPromises()
    expect(getManagedMockup).toHaveBeenCalledWith('m1')

    await applyServerEvent(query.client, { type: 'slots.changed', mockup_id: 'm2' })
    await flushPromises()
    expect(getManagedMockup).toHaveBeenCalledTimes(1)

    await applyServerEvent(query.client, { type: 'slots.changed', mockup_id: 'm1' })
    await flushPromises()
    expect(getManagedMockup).toHaveBeenCalledTimes(2)
  })
})
