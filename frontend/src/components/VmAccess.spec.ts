import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import VmAccess from '@/components/VmAccess.vue'
import type { ReservationVmInfo } from '@/types'
import es from '@/i18n/locales/es.json'

const i18n = createI18n({ legacy: false, locale: 'es', messages: { es } })
const URL = 'https://isard.example.org/vw/token-abc'
const AT = '2030-01-01T09:45:00Z' // 10:45 en Madrid

function render(vm: ReservationVmInfo | null, forTeacher = false) {
  return mount(VmAccess, { props: { vm, forTeacher }, global: { plugins: [i18n] } })
}

describe('VmAccess', () => {
  // «Hoy» es el 1 de enero de 2030 por la mañana (hora de Madrid).
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2030-01-01T07:00:00Z'))
  })
  afterEach(() => vi.useRealTimers())

  it('con el acceso abierto muestra el botón con el enlace, en una pestaña nueva', () => {
    const link = render({ status: 'ready', access_url: URL, access_from: null }).get('a')
    expect(link.attributes('href')).toBe(URL)
    expect(link.attributes('target')).toBe('_blank')
    expect(link.attributes('rel')).toContain('noopener')
    expect(link.text()).toBe('Acceder a la máquina')
  })

  it('el profesorado ve el botón para abrir la máquina del alumno', () => {
    const wrapper = render({ status: 'ready', access_url: URL, access_from: null }, true)
    expect(wrapper.get('a').text()).toBe('Abrir la máquina del alumno')
  })

  it.each([
    ['scheduled', 'Máquina disponible a partir de las 10:45'],
    ['queued', 'La máquina empezará a prepararse en un momento (acceso a las 10:45)'],
    ['preparing', 'Preparando la máquina (acceso a las 10:45)'],
    ['waiting', 'Máquina lista: acceso a partir de las 10:45'],
  ] as const)('estado %s: informa de la hora de acceso, sin enlace', (status, text) => {
    const wrapper = render({ status, access_url: null, access_from: AT })
    expect(wrapper.find('a').exists()).toBe(false)
    expect(wrapper.text()).toBe(text)
  })

  it('si la hora de acceso es de otro día, el mensaje dice qué día', () => {
    const wrapper = render({ status: 'scheduled', access_url: null, access_from: '2030-01-02T21:04:00Z' })
    expect(wrapper.text()).toBe('Máquina disponible el miércoles, 2 de enero a partir de las 22:04')
  })

  it.each([
    ['scheduled', null, 'La máquina empezará a prepararse en un momento'],
    ['queued', null, 'La máquina empezará a prepararse en un momento'],
    ['preparing', null, 'Preparando la máquina…'],
    ['waiting', null, 'Abriendo el acceso a la máquina…'],
    ['scheduled', '2030-01-01T06:44:00Z', 'La máquina empezará a prepararse en un momento'],
    ['queued', '2030-01-01T06:44:00Z', 'La máquina empezará a prepararse en un momento'],
    ['waiting', '2030-01-01T06:44:00Z', 'Abriendo el acceso a la máquina…'],
  ] as const)('estado %s con acceso %s: nunca anuncia una hora pasada', (status, from, text) => {
    const wrapper = render({ status, access_url: null, access_from: from })
    expect(wrapper.text()).toBe(text)
    expect(wrapper.text()).not.toMatch(/\d{1,2}:\d{2}/)
  })

  it('a la hora de prepararla, y hasta que el worker crea la máquina, no dice que se está preparando', () => {
    const queued = render({ status: 'queued', access_url: null, access_from: null })
    expect(queued.text()).not.toContain('Preparando')
    const preparing = render({ status: 'preparing', access_url: null, access_from: null })
    expect(preparing.text()).toBe('Preparando la máquina…')
  })

  it.each([
    ['scheduled', AT, 'neutral'],
    ['scheduled', null, 'warn'],
    ['queued', null, 'warn'],
    ['preparing', null, 'warn'],
    ['failed', null, 'danger'],
  ] as const)('estado %s con acceso %s: color %s', (status, from, variant) => {
    const badge = render({ status, access_url: null, access_from: from }).get('.badge')
    expect(badge.classes()).toContain(`badge--${variant}`)
  })

  it('el profesorado ve los mismos estados que el alumno', () => {
    const wrapper = render({ status: 'queued', access_url: null, access_from: null }, true)
    expect(wrapper.text()).toBe('La máquina empezará a prepararse en un momento')
  })

  it('el botón de acceso no usa el color de la marca (no parece una acción destructiva)', () => {
    const link = render({ status: 'ready', access_url: URL, access_from: null }).get('a')
    expect(link.classes()).toContain('button-access')
    expect(link.classes()).not.toContain('button-primary')
  })

  it('si la máquina falla lo dice', () => {
    expect(render({ status: 'failed', access_url: null, access_from: null }).text()).toBe(
      'No se ha podido preparar la máquina',
    )
  })

  it('sin máquina o con el acceso terminado no muestra nada', () => {
    expect(render(null).html()).toBe('<!--v-if-->')
    expect(render({ status: 'ended', access_url: null, access_from: null }).html()).toBe('<!--v-if-->')
  })
})
