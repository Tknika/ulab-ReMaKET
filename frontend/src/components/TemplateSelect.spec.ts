import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import TemplateSelect from '@/components/TemplateSelect.vue'
import type { IsardTemplate } from '@/types'
import { createTestQuery } from '@/test-utils/query'
import { applyServerEvent } from '@/queries/events'

const listIsardTemplates = vi.fn()
vi.mock('@/api/mockups', () => ({
  listIsardTemplates: (...a: unknown[]) => listIsardTemplates(...a),
}))

const i18n = createI18n({
  legacy: false,
  locale: 'es',
  messages: {
    es: {
      teacher_mockups: {
        isard_template: 'Plantilla de IsardVDI',
        template_placeholder: 'Busca…',
        template_hint: 'Solo plantillas compartidas',
        template_clear: 'Quitar la plantilla',
        template_loading: 'Cargando plantillas…',
        template_no_results: 'No hay plantillas que coincidan.',
        template_load_error: 'No se pudieron cargar.',
        template_retry: 'Reintentar',
      },
    },
  },
})

const PLC: IsardTemplate = {
  id: 't-plc',
  name: 'PLC Siemens',
  description: 'Laboratorio de automatismos',
  owner: 'Ana',
}
const CNC: IsardTemplate = { id: 't-cnc', name: 'CNC Fanuc', description: null, owner: 'Beñat' }

let query = createTestQuery()

function mountSelect(props: { templateId?: string | null; templateName?: string | null; disabled?: boolean } = {}) {
  query = createTestQuery()
  return mount(TemplateSelect, {
    props: { templateId: null, templateName: null, ...props },
    global: { plugins: [i18n, query.plugin] },
    attachTo: document.body,
  })
}

async function open(wrapper: ReturnType<typeof mountSelect>) {
  await wrapper.get('input').trigger('focus')
  await flushPromises()
}

describe('TemplateSelect', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
    listIsardTemplates.mockReset().mockResolvedValue([PLC, CNC])
  })

  it('no consulta IsardVDI hasta que se abre el selector', async () => {
    const wrapper = mountSelect()
    await flushPromises()
    expect(listIsardTemplates).not.toHaveBeenCalled()

    await open(wrapper)
    expect(listIsardTemplates).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('una plantilla nueva en IsardVDI aparece sola en la lista, sin consultar antes de abrirla', async () => {
    const wrapper = mountSelect()
    await applyServerEvent(query.client, { type: 'isard_templates.changed' })
    await flushPromises()
    expect(listIsardTemplates).not.toHaveBeenCalled()

    await open(wrapper)
    expect(wrapper.text()).not.toContain('Robot ABB')
    listIsardTemplates.mockResolvedValue([PLC, CNC, { id: 't-abb', name: 'Robot ABB', description: null, owner: 'Ane' }])
    await applyServerEvent(query.client, { type: 'isard_templates.changed' })
    await flushPromises()
    expect(wrapper.text()).toContain('Robot ABB')
    wrapper.unmount()
  })

  it('cerrado muestra el nombre guardado, nunca el identificador', async () => {
    const wrapper = mountSelect({ templateId: 't-plc', templateName: 'PLC Siemens' })
    expect((wrapper.get('input').element as HTMLInputElement).value).toBe('PLC Siemens')
    expect(wrapper.html()).not.toContain('t-plc')
    expect(listIsardTemplates).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('lista las plantillas con su nombre y su autor', async () => {
    const wrapper = mountSelect()
    await open(wrapper)

    const options = wrapper.findAll('[role="option"]')
    expect(options.map((o) => o.find('.template-select__name').text())).toEqual(['PLC Siemens', 'CNC Fanuc'])
    expect(options[0].text()).toContain('Ana')
    expect(options[1].text()).toContain('Beñat')
    wrapper.unmount()
  })

  it('filtra al escribir por nombre, descripción o propietario sin distinguir mayúsculas', async () => {
    const wrapper = mountSelect()
    await open(wrapper)

    for (const [query, expected] of [
      ['plc', ['PLC Siemens']],
      ['AUTOMATISMOS', ['PLC Siemens']],
      ['beñat', ['CNC Fanuc']],
    ] as const) {
      await wrapper.get('input').setValue(query)
      expect(wrapper.findAll('[role="option"] .template-select__name').map((o) => o.text())).toEqual(expected)
    }
    expect(listIsardTemplates).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('avisa cuando no hay resultados', async () => {
    const wrapper = mountSelect()
    await open(wrapper)
    await wrapper.get('input').setValue('zzz')
    expect(wrapper.find('[role="status"]').text()).toContain('No hay plantillas que coincidan.')
    wrapper.unmount()
  })

  it('al elegir con el ratón emite la plantilla y se cierra', async () => {
    const wrapper = mountSelect()
    await open(wrapper)
    await wrapper.findAll('[role="option"]')[1].trigger('click')

    expect(wrapper.emitted('select')).toEqual([[CNC]])
    expect(wrapper.get('input').attributes('aria-expanded')).toBe('false')
    wrapper.unmount()
  })

  describe('teclado', () => {
    it('las flechas mueven la opción activa y Enter la elige', async () => {
      const wrapper = mountSelect()
      await open(wrapper)
      const input = wrapper.get('input')

      expect(input.attributes('aria-activedescendant')).toBe(wrapper.findAll('[role="option"]')[0].attributes('id'))
      await input.trigger('keydown', { key: 'ArrowDown' })
      expect(input.attributes('aria-activedescendant')).toBe(wrapper.findAll('[role="option"]')[1].attributes('id'))
      await input.trigger('keydown', { key: 'ArrowDown' }) // no pasa del último
      expect(input.attributes('aria-activedescendant')).toBe(wrapper.findAll('[role="option"]')[1].attributes('id'))
      await input.trigger('keydown', { key: 'ArrowUp' })
      await input.trigger('keydown', { key: 'Enter' })

      expect(wrapper.emitted('select')).toEqual([[PLC]])
      wrapper.unmount()
    })

    it('Enter con la lista abierta no envía el formulario', async () => {
      const wrapper = mountSelect()
      await open(wrapper)
      const event = new KeyboardEvent('keydown', { key: 'Enter', cancelable: true, bubbles: true })
      wrapper.get('input').element.dispatchEvent(event)
      expect(event.defaultPrevented).toBe(true)
      wrapper.unmount()
    })

    it('Enter con la lista cerrada no interfiere con el formulario', async () => {
      const wrapper = mountSelect()
      const event = new KeyboardEvent('keydown', { key: 'Enter', cancelable: true, bubbles: true })
      wrapper.get('input').element.dispatchEvent(event)
      expect(event.defaultPrevented).toBe(false)
      wrapper.unmount()
    })

    it('Escape cierra sin elegir', async () => {
      const wrapper = mountSelect()
      await open(wrapper)
      await wrapper.get('input').trigger('keydown', { key: 'Escape' })
      expect(wrapper.get('input').attributes('aria-expanded')).toBe('false')
      expect(wrapper.emitted('select')).toBeUndefined()
      wrapper.unmount()
    })

    it('la flecha abajo abre la lista cerrada', async () => {
      const wrapper = mountSelect()
      await wrapper.get('input').trigger('keydown', { key: 'ArrowDown' })
      await flushPromises()
      expect(wrapper.get('input').attributes('aria-expanded')).toBe('true')
      wrapper.unmount()
    })
  })

  describe('accesibilidad', () => {
    it('sigue el patrón combobox con lista asociada', async () => {
      const wrapper = mountSelect({ templateId: 't-cnc', templateName: 'CNC Fanuc' })
      const input = wrapper.get('input')
      expect(input.attributes('role')).toBe('combobox')
      expect(input.attributes('aria-expanded')).toBe('false')

      await open(wrapper)
      expect(input.attributes('aria-expanded')).toBe('true')
      const list = wrapper.get('[role="listbox"]')
      expect(input.attributes('aria-controls')).toBe(list.attributes('id'))
      expect(wrapper.get('label').attributes('for')).toBe(input.attributes('id'))

      const selected = wrapper.findAll('[role="option"]').filter((o) => o.attributes('aria-selected') === 'true')
      expect(selected).toHaveLength(1)
      expect(selected[0].text()).toContain('CNC Fanuc')
      wrapper.unmount()
    })

    it('la descripción de ayuda está asociada al campo', () => {
      const wrapper = mountSelect()
      const hint = wrapper.get(`#${wrapper.get('input').attributes('aria-describedby')}`)
      expect(hint.text()).toContain('Solo plantillas compartidas')
      wrapper.unmount()
    })

    it('el botón de quitar tiene nombre accesible', () => {
      const wrapper = mountSelect({ templateId: 't-plc', templateName: 'PLC Siemens' })
      expect(wrapper.get('button').attributes('aria-label')).toBe('Quitar la plantilla')
      wrapper.unmount()
    })
  })

  it('quitar la plantilla emite null', async () => {
    const wrapper = mountSelect({ templateId: 't-plc', templateName: 'PLC Siemens' })
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('select')).toEqual([[null]])
    wrapper.unmount()
  })

  it('sin plantilla elegida no hay botón de quitar', () => {
    const wrapper = mountSelect()
    expect(wrapper.find('button').exists()).toBe(false)
    wrapper.unmount()
  })

  it('deshabilitado no se abre ni consulta', async () => {
    const wrapper = mountSelect({ disabled: true })
    await wrapper.get('input').trigger('focus')
    expect(wrapper.get('input').attributes('aria-expanded')).toBe('false')
    expect(listIsardTemplates).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  describe('errores', () => {
    it('muestra el error de la API y permite reintentar', async () => {
      listIsardTemplates
        .mockReset()
        .mockRejectedValueOnce({ response: { data: { detail: 'No se pudo consultar IsardVDI' } } })
        .mockResolvedValueOnce([PLC])
      const wrapper = mountSelect()
      await open(wrapper)

      const alert = wrapper.get('[role="alert"]')
      expect(alert.text()).toContain('No se pudo consultar IsardVDI')
      expect(wrapper.findAll('[role="option"]')).toHaveLength(0)

      await alert.get('button').trigger('click')
      await flushPromises()
      expect(wrapper.find('[role="alert"]').exists()).toBe(false)
      expect(wrapper.findAll('[role="option"]')).toHaveLength(1)
      wrapper.unmount()
    })

    it('un fallo de carga no borra la plantilla ya elegida', async () => {
      listIsardTemplates.mockReset().mockRejectedValue(new Error('caído'))
      const wrapper = mountSelect({ templateId: 't-plc', templateName: 'PLC Siemens' })
      await open(wrapper)
      await wrapper.get('input').trigger('keydown', { key: 'Escape' })

      expect((wrapper.get('input').element as HTMLInputElement).value).toBe('PLC Siemens')
      expect(wrapper.emitted('select')).toBeUndefined()
      wrapper.unmount()
    })

    it('reabrir no vuelve a consultar si la carga fue correcta', async () => {
      const wrapper = mountSelect()
      await open(wrapper)
      await wrapper.get('input').trigger('keydown', { key: 'Escape' })
      await open(wrapper)
      expect(listIsardTemplates).toHaveBeenCalledTimes(1)
      wrapper.unmount()
    })
  })
})
