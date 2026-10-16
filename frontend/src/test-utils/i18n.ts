import { createI18n } from 'vue-i18n'
import type { I18n } from 'vue-i18n'

/**
 * Crea una instancia de i18n real (sin plugin global) para inyectar en los
 * componentes bajo test mediante `global.plugins`.
 */
export function createTestI18n(messages: Record<string, string> = {}): I18n {
  return createI18n({
    legacy: false,
    locale: 'es',
    fallbackLocale: 'es',
    messages: {
      es: {
        common: {
          cancel: 'Cancelar',
          confirm: 'Confirmar',
          close: 'Cerrar',
          error_generic: 'Ha ocurrido un error',
          name: 'Nombre',
          description: 'Descripción',
          ...messages,
        },
        teacher_mockups: {
          language_eu: 'Euskera',
          language_es: 'Castellano',
          language_en: 'English',
          resource_translations_hint: 'Añade una versión por idioma',
          add_language_version: 'Añadir idioma',
          type: 'Tipo',
          url: 'URL',
          material_type_pdf: 'PDF',
          material_type_url: 'URL',
          material_type_video: 'Vídeo',
        },
        upload: {
          select_pdf: 'Seleccionar PDF',
        },
      },
    },
  })
}
