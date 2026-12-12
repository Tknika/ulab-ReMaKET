import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createVersionNotice } from '@/composables/useNewVersion'
import NewVersionNotice from '@/components/NewVersionNotice.vue'
import es from '@/i18n/locales/es.json'
import eu from '@/i18n/locales/eu.json'
import en from '@/i18n/locales/en.json'

const reload = vi.fn()
const notice = createVersionNotice({ bundle: 'aaa', reload })
const isImpersonating = ref(false)
vi.mock('@/composables/useNewVersion', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/composables/useNewVersion')>()),
  useNewVersion: () => notice,
}))
vi.mock('@/composables/useAuth', () => ({ useAuth: () => ({ isImpersonating }) }))

function render(locale = 'es') {
  const i18n = createI18n({ legacy: false, locale, messages: { es, eu, en } })
  return mount(NewVersionNotice, { global: { plugins: [i18n] } })
}

describe('NewVersionNotice', () => {
  it('aparece con una versión nueva, recarga con su botón y se puede cerrar', async () => {
    const wrapper = render()
    expect(wrapper.find('[data-testid="new-version-notice"]').exists()).toBe(false)

    notice.serverVersion('bbb')
    await wrapper.vm.$nextTick()
    const box = wrapper.get('[data-testid="new-version-notice"]')
    expect(box.attributes('role')).toBe('status')
    expect(box.text()).toContain('Hay una nueva versión de ReMaKET')

    await wrapper.get('button.button-primary').trigger('click')
    expect(reload).toHaveBeenCalledTimes(1)

    await wrapper.get('button[aria-label="Ocultar el aviso"]').trigger('click')
    expect(wrapper.find('[data-testid="new-version-notice"]').exists()).toBe(false)
  })

  it.each([
    ['eu', 'ReMaKET-en bertsio berri bat dago.', 'Kargatu berriro'],
    ['en', 'A new version of ReMaKET is available.', 'Reload'],
  ])('tiene sus textos en %s', async (locale, message, button) => {
    notice.serverVersion('ccc')
    const wrapper = render(locale)
    await wrapper.vm.$nextTick()
    expect(wrapper.text()).toContain(message)
    expect(wrapper.get('button.button-primary').text()).toBe(button)
  })

  it('con la suplantación activa, queda por encima de su aviso', async () => {
    isImpersonating.value = true
    notice.serverVersion('ddd')
    const wrapper = render()
    await wrapper.vm.$nextTick()
    expect(wrapper.get('[data-testid="new-version-notice"]').classes()).toContain('bottom-20')
  })
})
