import type { QueryClient, QueryKey } from '@tanstack/vue-query'
import { queryKeys } from './keys'

/**
 * Traducción de los eventos del servidor (`GET /api/events`) a las claves de
 * datos que invalidan. Es el único sitio del frontend que conoce los eventos:
 * las pantallas solo leen sus datos con `useQuery` y una clave de `keys.ts`.
 *
 * Los eventos solo llevan un tipo y unos ids, nunca datos (ver
 * `backend/app/events.py`). Un evento que no está aquí se ignora.
 */
export type ServerEvent = { type: string } & Record<string, unknown>

export function keysFor(event: ServerEvent): QueryKey[] {
  switch (event.type) {
    case 'reservation.changed':
      return [queryKeys.myReservations]
    case 'mockup.devices_changed':
      // Muestran si responden los equipos (o cuántos hay): Mis reservas, los
      // gateways, Mis maquetas y la ficha de la maqueta.
      return [
        queryKeys.myReservations,
        queryKeys.gateways,
        queryKeys.managedMockups,
        ...(typeof event.mockup_id === 'string' ? [queryKeys.mockup(event.mockup_id)] : []),
      ]
    case 'linked_account.changed':
      return [queryKeys.myLinkedAccounts]
    case 'gateway.changed':
      // Mis maquetas muestra el estado del gateway de cada una.
      return typeof event.gateway_id === 'string'
        ? [queryKeys.gateways, queryKeys.gateway(event.gateway_id), queryKeys.managedMockups]
        : [queryKeys.gateways, queryKeys.managedMockups]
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
  await Promise.all(keysFor(event).map((queryKey) => client.invalidateQueries({ queryKey })))
}
