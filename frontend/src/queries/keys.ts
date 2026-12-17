/**
 * Claves de los datos que se leen con TanStack Query. Cada dato tiene la suya,
 * y `src/queries/events.ts` dice qué evento del servidor las invalida.
 *
 * Son jerárquicas: invalidar `['gateways']` invalida también
 * `['gateways', 'center']`.
 */
export const queryKeys = {
  /** Reservas: las del alumno y las del centro (profesorado). */
  reservations: ['reservations'] as const,
  myReservations: ['reservations', 'me'] as const,
  centerReservations: ['reservations', 'center'] as const,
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
  /** Las maquetas del centro (profesorado), borradores incluidos y con el estado de su gateway. */
  managedMockups: ['mockups', 'managed'] as const,
  /** Catálogo: las maquetas publicadas de todos los centros. */
  mockupCatalog: ['mockups', 'catalog'] as const,
  /** Datos de una maqueta: ficha de edición y franjas (profesorado)… */
  mockup: (id: string) => ['mockup', id] as const,
  managedMockup: (id: string) => ['mockup', id, 'managed'] as const,
  /** Recursos didácticos de la ficha pública (profesorado). */
  teachingResources: (id: string) => ['mockup', id, 'teaching_resources'] as const,
  /**
   * Ficha pública de una maqueta, con su calendario. Va por `slug` (es lo que
   * hay en la URL); los eventos la encuentran por el `id` de sus datos.
   */
  publicMockups: ['mockups', 'public'] as const,
  publicMockup: (slug: string) => ['mockups', 'public', slug] as const,
  /** Usuarios: todos (administración) y el alumnado del centro (profesorado). */
  users: ['users'] as const,
  adminUsers: ['users', 'all'] as const,
  centerStudents: ['users', 'students'] as const,
  /** Copias de seguridad del servidor (administración). */
  backups: ['backups'] as const,
  /** Historial de suplantaciones (administración): páginas y peticiones de cada una. */
  impersonations: ['impersonations'] as const,
  impersonationPage: (filters: object) => ['impersonations', 'page', filters] as const,
  impersonationRequests: (id: string) => ['impersonations', id, 'requests'] as const,
  /** Plantillas de IsardVDI que el centro puede usar en sus maquetas. */
  isardTemplates: ['isard_templates'] as const,
}
