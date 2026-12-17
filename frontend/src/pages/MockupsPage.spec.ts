import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { RouterLinkStub, flushPromises, mount } from '@vue/test-utils'
import { computed, ref } from 'vue'
import { createI18n } from 'vue-i18n'
import MockupsPage from '@/pages/MockupsPage.vue'
import type { ManagedMockupSummary, PublicMockupListItem, Role } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

vi.mock('@/api/mockups', () => ({
  getPublicMockups: vi.fn(),
  listManagedMockups: vi.fn(),
  deleteMockup: vi.fn(),
}))
vi.mock('@/composables/useLocale', async () => {
  const { ref } = await import('vue')
  return { useLocale: () => ({ currentLocale: ref('es') }) }
})
const role = ref<Role | null>(null)
vi.mock('@/composables/useAuth', () => ({
  useAuth: () => ({ isTeacher: computed(() => role.value === 'TEACHER') }),
}))

import * as api from '@/api/mockups'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const item = (id: string, name: string, center: string) =>
  ({
    id,
    slug: id,
    translations: [{ language: 'ES', name, short_description: '' }],
    training_center_name: center,
    image_url: null,
  }) as unknown as PublicMockupListItem
const managed = (id: string, name: string, isPublished: boolean) =>
  ({
    id,
    slug: id,
    translations: [{ language: 'ES', name, short_description: '' }],
    is_published: isPublished,
    gateway: null,
  }) as unknown as ManagedMockupSummary

// El centro del profesor tiene una publicada (también en el catálogo) y un borrador.
const CATALOG = [item('plc', 'Maqueta PLC', 'CIFP Demo'), item('embotellado', 'Embotellado', 'IES Ejemplo')]
const OWN = [managed('plc', 'Maqueta PLC', true), managed('neumatica', 'Banco neumático', false)]

let query = createTestQuery()

function render() {
  query = createTestQuery()
  return mount(MockupsPage, {
    global: { plugins: [i18n, query.plugin], stubs: { RouterLink: RouterLinkStub } },
  })
}

describe('MockupsPage', () => {
  beforeEach(() => {
    vi.mocked(api.getPublicMockups).mockResolvedValue(CATALOG)
    vi.mocked(api.listManagedMockups).mockResolvedValue(OWN)
  })
  afterEach(() => {
    vi.clearAllMocks()
    role.value = null
  })

  it('profesorado: primero las de su centro, borradores incluidos, y debajo las de otros centros sin repetir', async () => {
    role.value = 'TEACHER'
    const wrapper = render()
    await flushPromises()

    const text = wrapper.text()
    expect(text.indexOf('De tu centro')).toBeLessThan(text.indexOf('Otros centros'))
    const own = wrapper.findAll('[data-test="own-mockup"]').map((c) => c.text())
    expect(own).toHaveLength(2)
    expect(own[1]).toContain('Banco neumático')

    const others = wrapper.get('[data-test="catalog"]').text()
    expect(others).toContain('Embotellado')
    expect(others).not.toContain('Maqueta PLC')
    // Una sola petición de las del centro para el bloque y para el filtro.
    expect(api.listManagedMockups).toHaveBeenCalledTimes(1)
  })

  it('profesorado: si todas las publicadas son de su centro, «Otros centros» lo dice', async () => {
    role.value = 'TEACHER'
    vi.mocked(api.getPublicMockups).mockResolvedValue([CATALOG[0]])
    const wrapper = render()
    await flushPromises()
    expect(wrapper.find('[data-test="catalog"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Todavía no hay maquetas publicadas de otros centros')
  })

  it('alumnado: el catálogo entero, sin bloques ni maquetas del centro', async () => {
    role.value = 'STUDENT'
    const wrapper = render()
    await flushPromises()

    expect(wrapper.text()).not.toContain('De tu centro')
    expect(wrapper.text()).not.toContain('Otros centros')
    const catalog = wrapper.get('[data-test="catalog"]').text()
    expect(catalog).toContain('Maqueta PLC')
    expect(catalog).toContain('Embotellado')
    expect(api.listManagedMockups).not.toHaveBeenCalled()
  })

  it('el catálogo se actualiza solo cuando cambia una maqueta', async () => {
    role.value = 'STUDENT'
    const wrapper = render()
    await flushPromises()

    vi.mocked(api.getPublicMockups).mockResolvedValue([...CATALOG, item('robot', 'Robot colaborativo', 'IES Ejemplo')])
    await applyServerEvent(query.client, { type: 'mockup.changed', mockup_id: 'robot' })
    await flushPromises()
    expect(wrapper.get('[data-test="catalog"]').text()).toContain('Robot colaborativo')
  })
})
