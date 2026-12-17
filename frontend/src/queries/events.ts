import type { InvalidateQueryFilters, QueryClient, QueryKey } from '@tanstack/vue-query'
import { queryKeys } from './keys'

/**
 * Traducción de los eventos del servidor (`GET /api/events`) a los datos que
 * invalidan. Es el único sitio del frontend que conoce los eventos: las
 * pantallas solo leen sus datos con `useQuery` y una clave de `keys.ts`.
 *
 * Los eventos solo llevan un tipo y unos ids, nunca datos (ver
 * `backend/app/events/`). Un evento que no está aquí se ignora.
 */
export type ServerEvent = { type: string } & Record<string, unknown>

const key = (queryKey: QueryKey): InvalidateQueryFilters => ({ queryKey })

/** Lo que se ve de una maqueta: su ficha (profesorado) y su ficha pública, que va por `slug`. */
function mockupData(mockupId: unknown): InvalidateQueryFilters[] {
  if (typeof mockupId !== 'string') return []
  return [
    key(queryKeys.mockup(mockupId)),
    {
      queryKey: queryKeys.publicMockups,
      predicate: (query) => (query.state.data as { id?: string } | undefined)?.id === mockupId,
    },
  ]
}

export function filtersFor(event: ServerEvent): InvalidateQueryFilters[] {
  switch (event.type) {
    case 'reservation.changed':
      // Mis reservas (alumno) y las reservas del centro (profesorado).
      return [key(queryKeys.reservations)]
    case 'slots.changed':
      // El calendario de la maqueta (ficha pública y franjas del profesorado) y
      // las reservas que cuentan las maquetas del centro.
      return [...mockupData(event.mockup_id), key(queryKeys.managedMockups)]
    case 'mockup.changed':
      // Sus fichas, las maquetas del centro y el catálogo (nombre, imagen, si
      // está publicada…).
      return [...mockupData(event.mockup_id), key(queryKeys.managedMockups), key(queryKeys.mockupCatalog)]
    case 'mockup.devices_changed':
      // Muestran si responden los equipos (o cuántos hay): Mis reservas, los
      // gateways, las maquetas del centro y la ficha de la maqueta.
      return [
        key(queryKeys.myReservations),
        key(queryKeys.gateways),
        key(queryKeys.managedMockups),
        ...(typeof event.mockup_id === 'string' ? [key(queryKeys.mockup(event.mockup_id))] : []),
      ]
    case 'user.changed':
      return [key(queryKeys.users)]
    case 'isard_templates.changed':
      return [key(queryKeys.isardTemplates)]
    case 'linked_account.changed':
      // El perfil del usuario y, en la administración, la lista de usuarios.
      return [key(queryKeys.myLinkedAccounts), key(queryKeys.adminUsers)]
    case 'gateway.changed':
      // Las maquetas del centro muestran el estado del gateway de cada una.
      return typeof event.gateway_id === 'string'
        ? [key(queryKeys.gateways), key(queryKeys.gateway(event.gateway_id)), key(queryKeys.managedMockups)]
        : [key(queryKeys.gateways), key(queryKeys.managedMockups)]
    case 'backups.changed':
      return [key(queryKeys.backups)]
    case 'impersonations.changed':
      // Sin ids: la lista y las peticiones abiertas.
      return [key(queryKeys.impersonations)]
    default:
      return []
  }
}

/** Invalida todo: se han podido perder eventos. Se vuelven a pedir los datos en pantalla. */
export function resync(client: QueryClient): Promise<void> {
  return client.invalidateQueries()
}

/** Aplica un evento del servidor a la caché. */
export async function applyServerEvent(client: QueryClient, event: ServerEvent): Promise<void> {
  if (event.type === 'resync') return resync(client)
  await Promise.all(filtersFor(event).map((filters) => client.invalidateQueries(filters)))
}
