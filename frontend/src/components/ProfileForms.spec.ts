import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { computed, ref } from 'vue'
import ProfileForms from '@/components/ProfileForms.vue'
import type { AuthUser } from '@/types'
import es from '@/i18n/locales/es.json'

// El usuario de la sesión: al recargar la página llega después de montarse la pantalla.
const user = ref<AuthUser | null>(null)
const fetchMe = vi.fn()
vi.mock('@/composables/useAuth', () => ({
  useAuth: () => ({ user, fetchMe, isImpersonating: computed(() => false) }),
}))

const updateProfile = vi.fn()
vi.mock('@/api/users', () => ({
  updateProfile: (...a: unknown[]) => updateProfile(...a),
  changePassword: vi.fn(),
}))

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

function authUser(overrides: Partial<AuthUser> = {}): AuthUser {
  return {
    id: 'u1',
    email: 'miren@remaket.local',
    first_name: 'Miren',
    last_name: 'Etxeberria',
    role: 'STUDENT',
    locale: 'EU',
    must_change_password: false,
    training_center_id: null,
    training_center_name: null,
    ...overrides,
  }
}

function mountForms() {
  return mount(ProfileForms, { global: { plugins: [i18n] } })
}

function fields(wrapper: ReturnType<typeof mountForms>) {
  const [firstName, lastName] = wrapper.findAll<HTMLInputElement>('input[type="text"]')
  return {
    first_name: firstName!.element.value,
    last_name: lastName!.element.value,
    locale: wrapper.find<HTMLSelectElement>('select').element.value,
  }
}

describe('ProfileForms', () => {
  beforeEach(() => {
    user.value = null
    fetchMe.mockReset()
    updateProfile.mockReset().mockResolvedValue(undefined)
  })

  it('se rellena con el usuario cargado al montarse', async () => {
    user.value = authUser()
    const wrapper = mountForms()
    await flushPromises()
    expect(fields(wrapper)).toEqual({ first_name: 'Miren', last_name: 'Etxeberria', locale: 'EU' })
  })

  it('se monta antes de tener el usuario y se rellena cuando llega', async () => {
    const wrapper = mountForms()
    expect(fields(wrapper)).toEqual({ first_name: '', last_name: '', locale: 'ES' })

    user.value = authUser({ locale: 'EN' })
    await flushPromises()

    expect(fields(wrapper)).toEqual({ first_name: 'Miren', last_name: 'Etxeberria', locale: 'EN' })
  })

  it('no pisa lo que se está editando si el usuario cambia', async () => {
    user.value = authUser()
    const wrapper = mountForms()
    await wrapper.findAll('input[type="text"]')[0]!.setValue('Ane')

    user.value = authUser({ last_name: 'Goikoetxea' })
    await flushPromises()

    expect(fields(wrapper)).toEqual({ first_name: 'Ane', last_name: 'Etxeberria', locale: 'EU' })
  })

  it('tras guardar, lo guardado es el punto de partida y sigue al usuario', async () => {
    user.value = authUser()
    fetchMe.mockImplementation(async () => {
      user.value = authUser({ first_name: 'Ane' })
    })
    const wrapper = mountForms()
    await wrapper.findAll('input[type="text"]')[0]!.setValue('Ane')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(updateProfile).toHaveBeenCalledWith({ first_name: 'Ane', last_name: 'Etxeberria', locale: 'EU' })

    // Sin cambios pendientes: un cambio posterior del usuario se refleja.
    user.value = authUser({ first_name: 'Ane', locale: 'ES' })
    await flushPromises()
    expect(fields(wrapper)).toEqual({ first_name: 'Ane', last_name: 'Etxeberria', locale: 'ES' })
  })
})
