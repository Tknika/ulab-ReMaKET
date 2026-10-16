/**
 * Validación de recursos de maqueta (materiales, prácticas, ejemplos y
 * recursos docentes).
 *
 * Un recurso se descarta al guardar si le falta el título o el archivo, lo que
 * antes ocurría en silencio. Estas funciones son la única fuente de verdad y
 * se usan tanto para marcar los campos en el editor como para bloquear el
 * guardado con un aviso. Un elemento completamente vacío se considera
 * "sin empezar" y se ignora sin molestar al usuario.
 *
 * Los tipos son estructurales para poder usarse desde el editor y desde la
 * página sin crear dependencias circulares con el componente.
 */

export interface ResourceLikeTranslation {
  language: string
  title: string
  description: string | null
  url: string | null
  pdf_url: string | null
}

export interface ResourceLikeItem {
  translations: ResourceLikeTranslation[]
}

/** Archivo del recurso: `url` en materiales, `pdf_url` en el resto. */
export function resourceFile(
  tr: ResourceLikeTranslation,
  isMaterial: boolean,
): string {
  return ((isMaterial ? tr.url : tr.pdf_url) ?? '').trim()
}

/** El usuario aún no ha escrito nada: no se marca ni se bloquea. */
export function isBlankTranslation(
  tr: ResourceLikeTranslation,
  isMaterial: boolean,
): boolean {
  return (
    !tr.title.trim() && !resourceFile(tr, isMaterial) && !(tr.description ?? '').trim()
  )
}

/** Empezado pero le falta el título o el archivo: se perdería al guardar. */
export function isIncompleteTranslation(
  tr: ResourceLikeTranslation,
  isMaterial: boolean,
): boolean {
  if (isBlankTranslation(tr, isMaterial)) return false
  return !tr.title.trim() || !resourceFile(tr, isMaterial)
}

export function itemHasIncompleteTranslations(
  item: ResourceLikeItem,
  isMaterial: boolean,
): boolean {
  return item.translations.some((tr) => isIncompleteTranslation(tr, isMaterial))
}

/** ¿Hay algún recurso empezado pero incompleto en cualquiera de los grupos? */
export function hasIncompleteResources(
  groups: { items: ResourceLikeItem[]; isMaterial: boolean }[],
): boolean {
  return groups.some((group) =>
    group.items.some((item) => itemHasIncompleteTranslations(item, group.isMaterial)),
  )
}
