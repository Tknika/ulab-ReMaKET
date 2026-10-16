import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import FormField from '@/components/base/FormField.vue'
import StatusBadge from '@/components/base/StatusBadge.vue'
import ConfirmDialog from '@/components/base/ConfirmDialog.vue'
import ButtonLoading from '@/components/base/ButtonLoading.vue'
import LanguageSelect from '@/components/base/LanguageSelect.vue'
import { createTestI18n } from '@/test-utils/i18n'

const global = { plugins: [createTestI18n()] }

afterEach(() => {
  // Los diálogos se teletransportan a <body>; limpiamos entre tests.
  document.body.innerHTML = ''
})

describe('FormField', () => {
  it('renderiza la etiqueta', () => {
    const wrapper = mount(FormField, { props: { label: 'Nombre' }, global })
    expect(wrapper.text()).toContain('Nombre')
  })

  it('no renderiza la fila de etiqueta si no hay label ni slot', () => {
    const wrapper = mount(FormField, { global })
    expect(wrapper.find('label').exists()).toBe(false)
  })

  it('renderiza el hint cuando se pasa', () => {
    const wrapper = mount(FormField, {
      props: { label: 'Email', hint: 'Formato válido' },
      global,
    })
    expect(wrapper.text()).toContain('Formato válido')
  })

  it('renderiza el slot por defecto', () => {
    const wrapper = mount(FormField, {
      props: { label: 'Nombre' },
      slots: { default: '<input class="mi-input" />' },
      global,
    })
    expect(wrapper.find('.mi-input').exists()).toBe(true)
  })

  it('usa el slot label si se proporciona', () => {
    const wrapper = mount(FormField, {
      slots: { label: '<span>Etiqueta custom</span>' },
      global,
    })
    expect(wrapper.text()).toContain('Etiqueta custom')
  })
})

describe('StatusBadge', () => {
  it('aplica la clase de variante', () => {
    const wrapper = mount(StatusBadge, {
      props: { variant: 'ok', label: 'Activo' },
      global,
    })
    expect(wrapper.classes()).toContain('badge--ok')
    expect(wrapper.text()).toContain('Activo')
  })

  it('usa neutral por defecto', () => {
    const wrapper = mount(StatusBadge, { props: { label: 'X' }, global })
    expect(wrapper.classes()).toContain('badge--neutral')
  })

  it('soporta todas las variantes', () => {
    for (const variant of ['ok', 'warn', 'danger', 'neutral'] as const) {
      const wrapper = mount(StatusBadge, { props: { variant }, global })
      expect(wrapper.classes()).toContain(`badge--${variant}`)
    }
  })

  it('renderiza el slot por encima del label', () => {
    const wrapper = mount(StatusBadge, {
      props: { label: 'ignorado' },
      slots: { default: 'Contenido' },
      global,
    })
    expect(wrapper.text()).toContain('Contenido')
  })
})

describe('ConfirmDialog', () => {
  // ModalShell usa <Teleport to="body">, así que hay que montar el componente
  // en el DOM y consultar document.body en lugar del wrapper.
  function mountDialog(props: Record<string, unknown>) {
    return mount(ConfirmDialog, {
      props: props as never,
      global,
      attachTo: document.body,
    })
  }

  it('no renderiza nada si open es false', () => {
    mountDialog({ open: false, title: 'T', message: 'M' })
    expect(document.body.textContent ?? '').not.toContain('M')
  })

  it('muestra título y mensaje cuando open es true', () => {
    mountDialog({ open: true, title: 'Eliminar', message: '¿Seguro?' })
    expect(document.body.textContent).toContain('Eliminar')
    expect(document.body.textContent).toContain('¿Seguro?')
  })

  it('emite confirm al pulsar el botón de confirmar', async () => {
    const wrapper = mountDialog({ open: true, title: 'T', message: 'M' })
    const buttons = document.body.querySelectorAll<HTMLButtonElement>('button')
    const confirmButton = buttons[buttons.length - 1]
    confirmButton.click()
    await wrapper.vm.$nextTick()
    expect(wrapper.emitted('confirm')).toHaveLength(1)
    expect(wrapper.emitted('cancel')).toBeUndefined()
  })

  it('emite cancel al pulsar el botón de cancelar', async () => {
    const wrapper = mountDialog({ open: true, title: 'T', message: 'M' })
    const buttons = document.body.querySelectorAll<HTMLButtonElement>('button')
    // El primer botón es el botón de cerrar del ModalShell; el siguiente, cancelar.
    buttons[1].click()
    await wrapper.vm.$nextTick()
    expect(wrapper.emitted('cancel')).toHaveLength(1)
  })

  it('permite etiquetas personalizadas', () => {
    mountDialog({
      open: true,
      title: 'T',
      message: 'M',
      confirmLabel: 'Borrar',
      cancelLabel: 'Volver',
    })
    expect(document.body.textContent).toContain('Borrar')
    expect(document.body.textContent).toContain('Volver')
  })
})

describe('ButtonLoading', () => {
  it('muestra el contenido del slot cuando no carga', () => {
    const wrapper = mount(ButtonLoading, {
      slots: { default: 'Guardar' },
      global,
    })
    expect(wrapper.text()).toContain('Guardar')
  })

  it('aplica la clase de la variante primaria por defecto', () => {
    const wrapper = mount(ButtonLoading, { slots: { default: 'X' }, global })
    expect(wrapper.classes()).toContain('button-primary')
  })

  it('aplica la clase de la variante indicada', () => {
    const wrapper = mount(ButtonLoading, {
      props: { variant: 'danger' },
      slots: { default: 'X' },
      global,
    })
    expect(wrapper.classes()).toContain('button-danger')
  })

  it('está deshabilitado mientras carga', () => {
    const wrapper = mount(ButtonLoading, {
      props: { loading: true },
      slots: { default: 'X' },
      global,
    })
    expect(wrapper.attributes('disabled')).toBeDefined()
  })

  it('está deshabilitado si disabled es true', () => {
    const wrapper = mount(ButtonLoading, {
      props: { disabled: true },
      slots: { default: 'X' },
      global,
    })
    expect(wrapper.attributes('disabled')).toBeDefined()
  })

  it('usa type button por defecto', () => {
    const wrapper = mount(ButtonLoading, { slots: { default: 'X' }, global })
    expect(wrapper.attributes('type')).toBe('button')
  })
})

describe('LanguageSelect', () => {
  it('renderiza las tres lenguas soportadas', () => {
    const wrapper = mount(LanguageSelect, {
      props: { modelValue: 'ES' },
      global,
    })
    const options = wrapper.findAll('option')
    expect(options).toHaveLength(3)
    expect(options.map((o) => o.element.value)).toEqual(['EU', 'ES', 'EN'])
  })

  it('emite update:modelValue al cambiar', async () => {
    const wrapper = mount(LanguageSelect, {
      props: { modelValue: 'ES' },
      global,
    })
    await wrapper.find('select').setValue('EU')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual(['EU'])
  })
})
