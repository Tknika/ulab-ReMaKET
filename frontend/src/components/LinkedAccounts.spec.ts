import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import LinkedAccounts from '@/components/LinkedAccounts.vue'
import type { LinkedAccount } from '@/types'
import es from '@/i18n/locales/es.json'

const listMyLinkedAccounts = vi.fn()
const syncLinkedAccount = vi.fn()
vi.mock('@/api/users', () => ({
  listMyLinkedAccounts: (...a: unknown[]) => listMyLinkedAccounts(...a),
  syncLinkedAccount: (...a: unknown[]) => syncLinkedAccount(...a),
}))

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

const LOGIN_URL = 'https://isard.example.org/login/form/remaket'

function account(overrides: Partial<LinkedAccount> = {}): LinkedAccount {
  return {
    provider: 'isard',
    status: 'LINKED',
    username: 'ana@usurbil.eus',
    login_url: LOGIN_URL,
    syncing: false,
    last_synced_at: null,
    ...overrides,
  }
}

async function mountAccounts() {
  const wrapper = mount(LinkedAccounts, { global: { plugins: [i18n] }, attachTo: document.body })
  await flushPromises()
  return wrapper
}

describe('LinkedAccounts', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
    listMyLinkedAccounts.mockReset()
    syncLinkedAccount.mockReset().mockResolvedValue(undefined)
  })
  afterEach(() => vi.useRealTimers())

  it('no se muestra a quien no tiene cuentas vinculadas', async () => {
    listMyLinkedAccounts.mockResolvedValue([])
    const wrapper = await mountAccounts()
    expect(wrapper.find('section').exists()).toBe(false)
    wrapper.unmount()
  })

  it('una cuenta vinculada muestra el usuario y el enlace para abrir IsardVDI', async () => {
    listMyLinkedAccounts.mockResolvedValue([account()])
    const wrapper = await mountAccounts()
    expect(wrapper.text()).toContain('IsardVDI')
    expect(wrapper.text()).toContain('Vinculada')
    expect(wrapper.text()).toContain('ana@usurbil.eus')
    const link = wrapper.get('a')
    expect(link.attributes('href')).toBe(LOGIN_URL)
    expect(link.attributes('target')).toBe('_blank')
    expect(link.attributes('rel')).toContain('noopener')
    expect(wrapper.text()).not.toContain('Sincronizar')
    wrapper.unmount()
  })

  it('la nota sobre la contraseña es discreta: solo en el tooltip del icono', async () => {
    listMyLinkedAccounts.mockResolvedValue([account()])
    const wrapper = await mountAccounts()
    const info = wrapper.get('.linked-account__info')
    expect(info.attributes('title')).toBe(es.linked_accounts.password_note)
    expect(info.attributes('aria-label')).toBe(es.linked_accounts.password_note)
    expect(wrapper.text()).not.toContain(es.linked_accounts.password_note)
    wrapper.unmount()
  })

  it('una cuenta pendiente se sincroniza con la contraseña de ReMaKET', async () => {
    listMyLinkedAccounts
      .mockResolvedValueOnce([account({ status: 'NEEDS_PASSWORD' })])
      .mockResolvedValue([account({ status: 'NEEDS_PASSWORD', syncing: true })])
    const wrapper = await mountAccounts()
    expect(wrapper.find('a').exists()).toBe(false) // sin cuenta lista no se ofrece abrirla
    expect(wrapper.text()).toContain('Pendiente')

    await wrapper.get('button.button-secondary').trigger('click')
    const input = document.body.querySelector<HTMLInputElement>('#linked-sync-password')!
    input.value = 'Mi-Clave-2026!'
    input.dispatchEvent(new Event('input'))
    document.body.querySelector('form')!.dispatchEvent(new Event('submit'))
    await flushPromises()

    expect(syncLinkedAccount).toHaveBeenCalledWith('isard', { password: 'Mi-Clave-2026!' })
    expect(wrapper.text()).toContain('Sincronizando')
    expect(document.body.querySelector('#linked-sync-password')).toBeNull()
    wrapper.unmount()
  })

  it('si la contraseña no es la de ReMaKET lo explica sin cerrar la ventana', async () => {
    listMyLinkedAccounts.mockResolvedValue([account({ status: 'ERROR' })])
    syncLinkedAccount.mockRejectedValue({ response: { data: { detail: 'La contraseña no coincide con la de Remaket' } } })
    const wrapper = await mountAccounts()
    expect(wrapper.text()).toContain('Error')

    await wrapper.get('button.button-secondary').trigger('click')
    document.body.querySelector('form')!.dispatchEvent(new Event('submit'))
    await flushPromises()

    expect(document.body.textContent).toContain('La contraseña no coincide con la de Remaket')
    expect(document.body.querySelector('#linked-sync-password')).not.toBeNull()
    wrapper.unmount()
  })

  it('mientras se sincroniza vuelve a consultar hasta que termina', async () => {
    vi.useFakeTimers()
    listMyLinkedAccounts
      .mockResolvedValueOnce([account({ status: 'NEEDS_PASSWORD', syncing: true })])
      .mockResolvedValue([account()])
    const wrapper = await mountAccounts()
    expect(wrapper.text()).toContain('Sincronizando')

    await vi.advanceTimersByTimeAsync(3000)
    await flushPromises()
    expect(listMyLinkedAccounts).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('Vinculada')

    await vi.advanceTimersByTimeAsync(10000)
    expect(listMyLinkedAccounts).toHaveBeenCalledTimes(2) // ya no hay nada pendiente
    wrapper.unmount()
  })
})
