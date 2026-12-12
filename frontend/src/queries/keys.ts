/**
 * Claves de los datos que se leen con TanStack Query. Cada dato tiene la suya,
 * y `src/queries/events.ts` dice qué evento del servidor las invalida.
 *
 * Son jerárquicas: invalidar `['gateways']` invalida también
 * `['gateways', 'center']`.
 */
export const queryKeys = {
  myReservations: ['reservations', 'me'] as const,
  myLinkedAccounts: ['linked_accounts', 'me'] as const,
  /** Listados de gateways (administración y centro). */
  gateways: ['gateways'] as const,
  adminGateways: ['gateways', 'all'] as const,
  centerGateways: ['gateways', 'center'] as const,
  /** Datos de un gateway: copias, registro… */
  gateway: (id: string) => ['gateway', id] as const,
  gatewayBackups: (id: string) => ['gateway', id, 'backups'] as const,
  gatewayLog: (id: string) => ['gateway', id, 'log'] as const,
  /** Conexión con IsardVDI (administración). */
  gatewayIsardSetup: (id: string) => ['gateway', id, 'isard'] as const,
  /** Mis maquetas (profesorado), con el estado de su gateway. */
  managedMockups: ['mockups', 'managed'] as const,
  /** Datos de una maqueta: ficha de edición… */
  mockup: (id: string) => ['mockup', id] as const,
  managedMockup: (id: string) => ['mockup', id, 'managed'] as const,
}
