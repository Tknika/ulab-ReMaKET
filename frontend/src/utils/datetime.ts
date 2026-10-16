/**
 * Utilidades de fecha y hora para Europe/Madrid.
 *
 * Todas las funciones de formato especifican explícitamente la zona horaria
 * Europe/Madrid para que el resultado sea correcto independientemente de la
 * configuración del navegador del usuario.
 */

const MADRID_TZ = 'Europe/Madrid'

/** Formatea sólo la hora (HH:MM) de un ISO string en horario de Madrid. */
export function formatMadridTime(iso: string, locale?: string): string {
  return new Date(iso).toLocaleTimeString(locale, {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: MADRID_TZ,
  })
}

/** Formatea fecha y hora de un ISO string en horario de Madrid. */
export function formatMadridDateTime(
  iso: string,
  locale?: string,
  options?: Omit<Intl.DateTimeFormatOptions, 'timeZone'>,
): string {
  return new Date(iso).toLocaleString(locale, {
    ...options,
    timeZone: MADRID_TZ,
  })
}

/**
 * Devuelve la fecha en formato 'YYYY-MM-DD' en horario de Madrid.
 * Usar en lugar de `iso.startsWith(dateStr)` para agrupar slots por día,
 * ya que la comparación de prefijo UTC puede fallar en horas cercanas a medianoche.
 */
export function toMadridDateStr(iso: string): string {
  // sv-SE produce consistentemente el formato YYYY-MM-DD
  return new Date(iso).toLocaleDateString('sv-SE', { timeZone: MADRID_TZ })
}

/**
 * Convierte una fecha y hora local de Madrid a un ISO string UTC.
 *
 * @param date - Fecha en formato 'YYYY-MM-DD'
 * @param time - Hora en formato 'HH:MM'
 *
 * El algoritmo calcula el offset real del DST para esa fecha concreta,
 * por lo que funciona correctamente tanto en horario CET (UTC+1) como CEST (UTC+2).
 */
export function buildMadridIsoDateTime(date: string, time: string): string {
  // 1. Parseamos la fecha/hora como si fuera UTC (valor provisional)
  const naiveUtc = new Date(`${date}T${time}:00Z`)

  // 2. Calculamos qué hora local muestra Madrid para ese instante UTC
  const madridStr = naiveUtc.toLocaleString('sv-SE', { timeZone: MADRID_TZ })
  //    sv-SE devuelve "YYYY-MM-DD HH:MM:SS"

  // 3. La diferencia entre la hora Madrid y la UTC provisional es el offset DST real
  const madridAsUtc = new Date(madridStr.replace(' ', 'T') + 'Z')
  const offsetMs = madridAsUtc.getTime() - naiveUtc.getTime()

  // 4. Restando el offset obtenemos el UTC real para la hora local Madrid indicada
  return new Date(naiveUtc.getTime() - offsetMs).toISOString()
}
