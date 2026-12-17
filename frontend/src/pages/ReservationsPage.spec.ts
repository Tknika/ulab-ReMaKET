import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { computed, defineComponent, h, ref } from 'vue'
import { createRouter, createMemoryHistory, type Router } from 'vue-router'
import { createI18n } from 'vue-i18n'
import ReservationsPage from '@/pages/ReservationsPage.vue'
import type { AuthUser, Role } from '@/types'
import es from '@/i18n/locales/es.json'

const user = ref<AuthUser | null>(null)
vi.mock('@/composables/useAuth', () => ({
  useAuth: () => ({ user, isTeacher: computed(() => user.value?.role === 'TEACHER') }),
}))

// Las listas tienen sus propios tests: aquí solo importa cuál se monta.
const CenterList = defineComponent({ name: 'TeacherReservationsManagement', render: () => h('p', 'lista del centro') })
const MineList = defineComponent({ name: 'MyReservationsList', render: () => h('p', 'lista propia') })

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

let wrapper: VueWrapper | undefined

async function render(role: Role | null, url = '/es/reservations'): Promise<{ wrapper: VueWrapper; router: Router }> {
  user.value = role ? ({ id: 'u1', role, first_name: 'Demo' } as AuthUser) : null
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:locale/reservations', component: ReservationsPage }],
  })
  await router.push(url)
  await router.isReady()
  wrapper = mount(ReservationsPage, {
    attachTo: document.body,
    global: {
      plugins: [router, i18n],
      stubs: { TeacherReservationsManagement: CenterList, MyReservationsList: MineList },
    },
  })
  return { wrapper, router }
}

function tab(w: VueWrapper, id: 'center' | 'mine') {
  return w.get(`#reservations-tab-${id}`)
}

describe('ReservationsPage', () => {
  afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
  })

  it('el profesorado abre «Del centro» por defecto', async () => {
    const { wrapper } = await render('TEACHER')
    expect(wrapper.get('h1').text()).toBe('Reservas')
    expect(wrapper.get('[role="tablist"]').attributes('aria-labelledby')).toBe(wrapper.get('h1').attributes('id'))
    expect(tab(wrapper, 'center').text()).toBe('Del centro')
    expect(tab(wrapper, 'center').attributes('aria-selected')).toBe('true')
    expect(tab(wrapper, 'mine').attributes('aria-selected')).toBe('false')
    expect(wrapper.findComponent(CenterList).exists()).toBe(true)
    // La otra pestaña no lee sus datos hasta que se abre.
    expect(wrapper.findComponent(MineList).exists()).toBe(false)
  })

  it('cada pestaña controla un panel que existe y la nombra', async () => {
    const { wrapper } = await render('TEACHER')
    for (const id of ['center', 'mine'] as const) {
      const panel = wrapper.get(`#${tab(wrapper, id).attributes('aria-controls')}`)
      expect(panel.attributes('role')).toBe('tabpanel')
      expect(panel.attributes('aria-labelledby')).toBe(`reservations-tab-${id}`)
    }
    expect(wrapper.get('#reservations-panel-center').attributes('hidden')).toBeUndefined()
    expect(wrapper.get('#reservations-panel-mine').attributes('hidden')).toBeDefined()
  })

  it('?tab=mine abre «Mías»', async () => {
    const { wrapper } = await render('TEACHER', '/es/reservations?tab=mine')
    expect(tab(wrapper, 'mine').attributes('aria-selected')).toBe('true')
    expect(wrapper.findComponent(MineList).exists()).toBe(true)
    expect(wrapper.findComponent(CenterList).exists()).toBe(false)
  })

  it('un valor desconocido de ?tab abre «Del centro»', async () => {
    const { wrapper } = await render('TEACHER', '/es/reservations?tab=otra')
    expect(tab(wrapper, 'center').attributes('aria-selected')).toBe('true')
  })

  it('al pulsar una pestaña la guarda en la URL sin añadir un paso al historial', async () => {
    const { wrapper, router } = await render('TEACHER')
    const push = vi.spyOn(router, 'push')

    await tab(wrapper, 'mine').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/es/reservations?tab=mine')
    expect(wrapper.findComponent(MineList).exists()).toBe(true)

    await tab(wrapper, 'center').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/es/reservations')
    expect(wrapper.findComponent(CenterList).exists()).toBe(true)
    expect(push).not.toHaveBeenCalled()
  })

  it('solo la pestaña activa entra en el orden de tabulación', async () => {
    const { wrapper } = await render('TEACHER', '/es/reservations?tab=mine')
    expect(tab(wrapper, 'mine').attributes('tabindex')).toBe('0')
    expect(tab(wrapper, 'center').attributes('tabindex')).toBe('-1')
  })

  it.each([
    ['ArrowRight', 'center', 'mine'],
    ['ArrowRight', 'mine', 'center'],
    ['ArrowLeft', 'center', 'mine'],
    ['ArrowLeft', 'mine', 'center'],
    ['Home', 'mine', 'center'],
    ['End', 'center', 'mine'],
  ] as const)('con %s pasa de «%s» a «%s» y le lleva el foco', async (key, from, to) => {
    const { wrapper, router } = await render('TEACHER', from === 'mine' ? '/es/reservations?tab=mine' : '/es/reservations')
    const start = tab(wrapper, from)
    ;(start.element as HTMLElement).focus()

    await start.trigger('keydown', { key })
    await flushPromises()

    expect(router.currentRoute.value.query.tab).toBe(to === 'mine' ? 'mine' : undefined)
    expect(tab(wrapper, to).attributes('aria-selected')).toBe('true')
    expect(document.activeElement).toBe(tab(wrapper, to).element)
  })

  it('otras teclas no cambian de pestaña', async () => {
    const { wrapper, router } = await render('TEACHER')
    await tab(wrapper, 'center').trigger('keydown', { key: 'ArrowDown' })
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/es/reservations')
  })

  it('el alumnado ve sus reservas sin pestañas, aunque la URL lleve ?tab', async () => {
    const { wrapper } = await render('STUDENT', '/es/reservations?tab=mine')
    expect(wrapper.get('h1').text()).toBe('Mis reservas')
    expect(wrapper.find('[role="tablist"]').exists()).toBe(false)
    expect(wrapper.findComponent(MineList).exists()).toBe(true)
    expect(wrapper.findComponent(CenterList).exists()).toBe(false)
  })

  it('hasta saber el rol no monta ninguna lista', async () => {
    const { wrapper } = await render(null)
    expect(wrapper.findComponent(MineList).exists()).toBe(false)
    expect(wrapper.findComponent(CenterList).exists()).toBe(false)
  })
})
