// Tipos de la API para el frontend.
//
// Todos son alias de los tipos generados a partir del OpenAPI del backend
// (api.generated.ts, con `make contract`), así que backend/app/schemas/ es la
// única fuente de verdad. Si un esquema Pydantic cambia sin regenerar los
// tipos, el CI falla (`make check-contract`); al regenerarlos, vue-tsc señala
// los componentes afectados.
//
// Los nombres se mantienen para no tener que cambiar los imports de la app.

import type { components, operations } from './api.generated'

type Schemas = components['schemas']

// Enums
export type Role = Schemas['Role']
export type Language = Schemas['Language']
export type MaterialType = Schemas['MaterialType']
export type ReservationStatus = Schemas['ReservationStatus']

// Auth
export type AuthUser = Schemas['AuthUserResponse']
export type AuthResponse = Schemas['AuthResponse']
export type ImpersonationResponse = Schemas['ImpersonationResponse']
export type LoginRequest = Schemas['LoginRequest']

// Users
export type ManagedUser = Schemas['ManagedUserResponse']
export type UpdateProfileRequest = Schemas['UpdateProfileRequest']
export type ChangePasswordRequest = Schemas['ChangePasswordRequest']
export type ForceChangePasswordRequest = Schemas['ForceChangePasswordRequest']
export type ForgotPasswordRequest = Schemas['ForgotPasswordRequest']
export type ResetPasswordRequest = Schemas['ResetPasswordRequest']
export type CreateManagedUserRequest = Schemas['CreateManagedUserRequest']
export type ManagedUserAdminRequest = Schemas['ManagedUserAdminRequest']
export type UpdateManagedUserRequest = Schemas['UpdateManagedUserRequest']
export type ChangeUserPasswordRequest = Schemas['ChangeUserPasswordRequest']
export type ImportStudentsCsvRequest = Schemas['ImportStudentsCsvRequest']
export type ImportStudentsCsvResult = Schemas['ImportStudentsCsvResult']

// Training centers
export type PublicTrainingCenter = Schemas['PublicTrainingCenterResponse']
export type ManagedTrainingCenter = Schemas['ManagedTrainingCenterResponse']
export type CreateTrainingCenterRequest = Schemas['CreateTrainingCenterRequest']

// Mockups
export type MockupImage = Schemas['MockupImageResponse']
export type MockupTranslation = Schemas['MockupTranslationResponse']
export type MaterialTranslation = Schemas['MaterialTranslationResponse']
export type DocumentTranslation = Schemas['DocumentTranslationResponse']
export type PublicMaterial = Schemas['PublicMaterialResponse']
export type DocumentItem = Schemas['DocumentItemResponse']
export type TeacherResource = Schemas['DocumentItemResponse']
export type AllowedCenter = Schemas['AllowedCenterResponse']
export type PublicAvailabilitySlot = Schemas['PublicAvailabilitySlotResponse']
export type ManagedAvailabilitySlot = Schemas['ManagedAvailabilitySlotResponse']
export type PublicMockupListItem = Schemas['PublicMockupListItem']
export type PublicMockupDetail = Schemas['PublicMockupDetail']
export type ManagedMockupSummary = Schemas['ManagedMockupSummary']
export type ManagedMockupDetail = Schemas['ManagedMockupDetail']
export type ManagedMockupInput = Schemas['ManagedMockupInput']
export type MockupNetworkInput = Schemas['MockupNetworkInput']
export type MockupNetwork = Schemas['MockupNetworkResponse']
export type AdminMockupSummary = Schemas['AdminMockupSummary']
export type ReservationByMockupRow = Schemas['ReservationByMockupRow']
export type ReservationByCenterRow = Schemas['ReservationByCenterRow']
export type AdminStatistics = Schemas['AdminStatisticsResponse']
export type IsardTemplate = Schemas['IsardTemplateResponse']

// Cuentas vinculadas (IsardVDI)
export type LinkedAccount = Schemas['LinkedAccountResponse']
export type LinkedAccountStatus = Schemas['LinkedAccountStatus']
export type LinkedAccountSummary = Schemas['LinkedAccountSummary']
export type SyncLinkedAccountRequest = Schemas['SyncLinkedAccountRequest']

// Gateways de las maquetas
export type Gateway = Schemas['GatewayResponse']
export type CenterGateway = Schemas['CenterGatewayResponse']
export type GatewayAssignment = Schemas['GatewayAssignment']
export type GatewayStatus = Schemas['GatewayStatusResponse']
export type GatewayConnection = Schemas['GatewayConnection']
export type GatewayTunnel = Schemas['GatewayTunnel']
export type GatewayConfigState = Schemas['GatewayConfigState']
export type GatewayTunnelDiagnosis = Schemas['GatewayTunnelDiagnosis']
export type TunnelCause = Schemas['TunnelCause']
export type GatewayEnrollment = Schemas['GatewayEnrollmentResponse']
export type GatewayInput = Schemas['GatewayInput']
export type GatewayIsardSetup = Schemas['GatewayIsardSetup']
export type GatewayAdminPassword = Schemas['GatewayAdminPassword']
export type GatewayAction = Schemas['GatewayAction']
export type GatewayLog = Schemas['GatewayLog']
export type GatewayBackup = Schemas['GatewayBackupResponse']

// Copias de seguridad del servidor (solo lectura)
export type BackupRun = Schemas['BackupRunResponse']
export type BackupStatus = Schemas['BackupStatusResponse']

// Historial de suplantaciones (administración)
export type ImpersonationSession = Schemas['ImpersonationSessionResponse']
export type ImpersonationPage = Schemas['ImpersonationPage']
export type ImpersonationRequest = Schemas['ImpersonationRequestResponse']
export type ImpersonationFilters = NonNullable<
  operations['list_impersonations_admin_impersonations_get']['parameters']['query']
>

// Availability slots
export type CreateAvailabilitySlotRequest = Schemas['CreateAvailabilitySlotRequest']
export type BatchAvailabilityRequest = Schemas['BatchAvailabilityRequest']
export type AvailabilitySlotResponse = Schemas['AvailabilitySlotResponse']
export type CancelSlotRequest = Schemas['CancelSlotRequest']
export type BulkCancelSlotsRequest = Schemas['BulkCancelSlotsRequest']

// Reservations
export type ReservationMockupInfo = Schemas['ReservationMockupInfo']
export type ReservationDeviceInfo = Schemas['ReservationDeviceInfo']
export type ReservationSlotInfo = Schemas['ReservationSlotInfo']
export type ReservationStudentInfo = Schemas['ReservationStudentInfo']
export type ReservationListItem = Schemas['ReservationListItem']
export type TeacherReservationListItem = Schemas['TeacherReservationListItem']
export type ReservationVmInfo = Schemas['ReservationVmInfo']
export type CreateReservationRequest = Schemas['CreateReservationRequest']
