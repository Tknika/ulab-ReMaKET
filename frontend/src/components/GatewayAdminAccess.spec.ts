import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import GatewayAdminAccess from '@/components/GatewayAdminAccess.vue'
import type { Gateway } from '@/types'
import es from '@/i18n/locales/es.json'
import { createTestQuery } from '@/test-utils/query'

vi.mock('@/api/gateways', () => ({
  revealGatewayAdminPassword: vi.fn(),
  rotateGatewayAdminPassword: vi.fn(),
}))

import * as api from '@/api/gateways'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })
// Valor de prueba (no es una credencial).
const SHOWN = 'contrasena-de-prueba'.toUpperCase()

const gateway = {
  id: 'g1',
  name: 'hex-01',
  admin_password_custodied: true,
  admin_password_set_at: '2030-01-01T08:00:00Z',
  admin_password_applied: false,
  admin_password_revealed_at: '2030-01-01T09:00:00Z',
  admin_password_revealed_by: 'Ane Admin',
} as Gateway

let query = createTestQuery()

function render(gw: Gateway = gateway) {
  query = createTestQuery()
  return mount(GatewayAdminAccess, {
    props: { gateway: gw },
    global: { plugins: [i18n, query.plugin] },
    attachTo: document.body,
  })
}

async function reveal() {
  const show = [...document.body.querySelectorAll('button')].find((b) => b.textContent?.includes('Mostrar'))!
  show.click()
  await flushPromises()
}

describe('GatewayAdminAccess', () => {
  afterEach(() => {
    vi.clearAllMocks()
    document.body.innerHTML = ''
  })

  it('oculta la contraseña hasta pedirla y avisa de que queda registrado', async () => {
    vi.mocked(api.revealGatewayAdminPassword).mockResolvedValue({
      username: 'admin', password: SHOWN, set_at: null, applied: false, previous_password: 'LA-DE-ANTES',
    })
    render()
    expect(document.body.textContent).not.toContain(SHOWN)
    expect(document.body.textContent).toContain('Cada consulta queda registrada')
    expect(document.body.textContent).toContain('por Ane Admin')

    const invalidate = vi.spyOn(query.client, 'invalidateQueries')
    await reveal()
    expect(api.revealGatewayAdminPassword).toHaveBeenCalledWith('g1')
    expect(document.body.textContent).toContain(SHOWN)
    expect(document.body.textContent).toContain('LA-DE-ANTES')
    expect(document.body.textContent).toContain('puede seguir con la contraseña anterior')
    // La consulta queda registrada: la lista se recarga para mostrarla.
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['gateways'] })
  })

  it('se actualiza cuando el gateway aplica la contraseña o alguien la cambia', async () => {
    vi.mocked(api.revealGatewayAdminPassword).mockResolvedValue({
      username: 'admin', password: SHOWN, set_at: null, applied: false, previous_password: 'LA-DE-ANTES',
    })
    const wrapper = render()
    await reveal()
    expect(document.body.textContent).toContain('puede seguir con la contraseña anterior')

    await wrapper.setProps({ gateway: { ...gateway, admin_password_applied: true } })
    expect(document.body.textContent).toContain(SHOWN)
    expect(document.body.textContent).not.toContain('LA-DE-ANTES')
    expect(document.body.textContent).not.toContain('puede seguir con la contraseña anterior')

    await wrapper.setProps({ gateway: { ...gateway, admin_password_set_at: '2030-01-02T08:00:00Z' } })
    expect(document.body.textContent).not.toContain(SHOWN)
  })

  it('sin contraseña custodiada lo explica', () => {
    render({ ...gateway, admin_password_custodied: false })
    expect(document.body.textContent).toContain('Aún no hay contraseña custodiada')
  })
})
