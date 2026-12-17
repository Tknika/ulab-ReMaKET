import { describe, expect, it } from 'vitest'
import type { QueryKey } from '@tanstack/vue-query'
import { createQueryClient } from '@/queries/client'
import { applyServerEvent, filtersFor } from '@/queries/events'
import { queryKeys } from '@/queries/keys'

const KEYS: QueryKey[] = [
  queryKeys.myReservations,
  queryKeys.centerReservations,
  queryKeys.myLinkedAccounts,
  queryKeys.adminGateways,
  queryKeys.centerGateways,
  queryKeys.gatewayBackups('g1'),
  queryKeys.gatewayLog('g1'),
  queryKeys.gatewayBackups('g2'),
  queryKeys.gatewayIsardSetup('g1'),
  queryKeys.managedMockups,
  queryKeys.mockupCatalog,
  queryKeys.managedMockup('m1'),
  queryKeys.managedMockup('m2'),
  queryKeys.publicMockup('plc'),
  queryKeys.publicMockup('robot'),
  queryKeys.adminUsers,
  queryKeys.centerStudents,
  queryKeys.isardTemplates,
  queryKeys.backups,
  queryKeys.impersonationPage({ limit: 50, offset: 0 }),
  queryKeys.impersonationRequests('s1'),
]

/** Datos de las fichas públicas: el evento las encuentra por el id. */
const DATA: Record<string, unknown> = {
  [JSON.stringify(queryKeys.publicMockup('plc'))]: { id: 'm1', slug: 'plc' },
  [JSON.stringify(queryKeys.publicMockup('robot'))]: { id: 'm2', slug: 'robot' },
}

/** Una caché con todos los datos cargados; devuelve las claves que quedan invalidadas. */
async function invalidatedBy(event: { type: string } & Record<string, unknown>): Promise<QueryKey[]> {
  const client = createQueryClient()
  for (const key of KEYS) client.setQueryData(key, DATA[JSON.stringify(key)] ?? [])
  await applyServerEvent(client, event)
  return KEYS.filter((key) => client.getQueryState(key)?.isInvalidated)
}

describe('eventos del servidor → claves de datos', () => {
  it('una reserva invalida Mis reservas y las reservas del centro', async () => {
    expect(await invalidatedBy({ type: 'reservation.changed', reservation_id: 'r1' })).toEqual([
      queryKeys.myReservations,
      queryKeys.centerReservations,
    ])
  })

  it('las franjas de una maqueta invalidan sus fichas y las maquetas del centro, no otras maquetas', async () => {
    expect(await invalidatedBy({ type: 'slots.changed', mockup_id: 'm1' })).toEqual([
      queryKeys.managedMockups,
      queryKeys.managedMockup('m1'),
      queryKeys.publicMockup('plc'),
    ])
  })

  it('los datos de una maqueta invalidan además el catálogo', async () => {
    expect(await invalidatedBy({ type: 'mockup.changed', mockup_id: 'm1' })).toEqual([
      queryKeys.managedMockups,
      queryKeys.mockupCatalog,
      queryKeys.managedMockup('m1'),
      queryKeys.publicMockup('plc'),
    ])
  })

  it('los equipos de una maqueta invalidan lo que muestra su estado, no otras maquetas', async () => {
    expect(await invalidatedBy({ type: 'mockup.devices_changed', mockup_id: 'm1' })).toEqual([
      queryKeys.myReservations,
      queryKeys.adminGateways,
      queryKeys.centerGateways,
      queryKeys.managedMockups,
      queryKeys.managedMockup('m1'),
    ])
  })

  it('un usuario invalida las listas de usuarios y alumnado', async () => {
    expect(await invalidatedBy({ type: 'user.changed', user_id: 'u1' })).toEqual([
      queryKeys.adminUsers,
      queryKeys.centerStudents,
    ])
  })

  it('el catálogo de IsardVDI invalida las plantillas', async () => {
    expect(await invalidatedBy({ type: 'isard_templates.changed' })).toEqual([queryKeys.isardTemplates])
  })

  it('una cuenta vinculada invalida las cuentas del usuario', async () => {
    expect(await invalidatedBy({ type: 'linked_account.changed', provider: 'isard' })).toEqual([
      queryKeys.myLinkedAccounts,
      queryKeys.adminUsers,
    ])
  })

  it('un gateway invalida los listados y sus datos, no los de otros gateways', async () => {
    expect(await invalidatedBy({ type: 'gateway.changed', gateway_id: 'g1' })).toEqual([
      queryKeys.adminGateways,
      queryKeys.centerGateways,
      queryKeys.gatewayBackups('g1'),
      queryKeys.gatewayLog('g1'),
      queryKeys.gatewayIsardSetup('g1'),
      queryKeys.managedMockups,
    ])
  })

  it('una copia de seguridad invalida solo su estado (no las copias de los gateways)', async () => {
    expect(await invalidatedBy({ type: 'backups.changed' })).toEqual([queryKeys.backups])
  })

  it('una suplantación invalida el historial y sus peticiones', async () => {
    expect(await invalidatedBy({ type: 'impersonations.changed' })).toEqual([
      queryKeys.impersonationPage({ limit: 50, offset: 0 }),
      queryKeys.impersonationRequests('s1'),
    ])
  })

  it('resync invalida todo', async () => {
    expect(await invalidatedBy({ type: 'resync' })).toEqual(KEYS)
  })

  it('hello y los eventos desconocidos no invalidan nada', async () => {
    expect(await invalidatedBy({ type: 'hello', version: '1.0.0' })).toEqual([])
    expect(await invalidatedBy({ type: 'otra.cosa', id: 'x' })).toEqual([])
    expect(filtersFor({ type: 'gateway.changed' })).toEqual([
      { queryKey: queryKeys.gateways },
      { queryKey: queryKeys.managedMockups },
    ])
  })
})
