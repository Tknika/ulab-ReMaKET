import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import DeviceStatusDot from '@/components/DeviceStatusDot.vue'
import MockupDevicesList from '@/components/MockupDevicesList.vue'
import es from '@/i18n/locales/es.json'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })

describe('estado de los equipos', () => {
  it.each([
    [true, 'Responde'],
    [false, 'No responde'],
    [null, 'Sin datos'],
  ])('%s → %s (siempre con texto, no solo color)', (reachable, text) => {
    const wrapper = mount(DeviceStatusDot, { props: { reachable }, global: { plugins: [i18n] } })
    expect(wrapper.text()).toBe(text)
  })

  it('la reserva muestra cada equipo con su dirección y su estado', () => {
    const wrapper = mount(MockupDevicesList, {
      props: {
        devices: [
          { name: 'PLC', address: '10.3.5.10', reachable: true },
          { name: 'Cámara', address: '10.3.5.20', reachable: false },
        ],
      },
      global: { plugins: [i18n] },
    })
    const items = wrapper.findAll('li').map((li) => li.text())
    expect(items[0]).toContain('PLC')
    expect(items[0]).toContain('10.3.5.10')
    expect(items[0]).toContain('Responde')
    expect(items[1]).toContain('No responde')
  })
})
