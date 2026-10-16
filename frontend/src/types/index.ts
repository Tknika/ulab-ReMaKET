// Types mirror of backend Pydantic schemas

export type Role = 'ADMIN' | 'TEACHER' | 'STUDENT'
export type Language = 'EU' | 'ES' | 'EN'
export type MaterialType = 'PDF' | 'URL' | 'VIDEO'
export type ReservationStatus = 'PENDING' | 'CONFIRMED' | 'CANCELLED'

// Auth
export interface AuthUser {
  id: string
  first_name: string
  last_name: string
  email: string
  role: Role
  locale: Language
  training_center_id: string | null
  training_center_name: string | null
  must_change_password: boolean
}

export interface AuthResponse {
  access_token: string
  user: AuthUser
}

export interface LoginRequest {
  email: string
  password: string
}

// Users
export interface ManagedUser {
  id: string
  first_name: string
  last_name: string
  email: string
  role: Role
  locale: Language
  is_active: boolean
  must_change_password: boolean
  training_center_id: string | null
  training_center_name: string | null
  created_at: string
}

export interface UpdateProfileRequest {
  first_name: string
  last_name: string
  locale: Language
}

export interface ChangePasswordRequest {
  current_password: string
  new_password: string
}

export interface ForceChangePasswordRequest {
  new_password: string
}

export interface ForgotPasswordRequest {
  email: string
}

export interface ResetPasswordRequest {
  token: string
  new_password: string
}

export interface CreateManagedUserRequest {
  first_name: string
  last_name: string
  email: string
  password: string
  locale: Language
  training_center_id?: string | null
}

export interface ManagedUserAdminRequest extends CreateManagedUserRequest {
  role: Role
  is_active?: boolean
}

export interface UpdateManagedUserRequest {
  first_name: string
  last_name: string
  email: string
  role: Role
  locale: Language
  training_center_id: string | null
  is_active: boolean
}

export interface ImportStudentsCsvRequest {
  csv_content: string
  default_locale?: Language
}

export interface ImportStudentsCsvResult {
  created_count: number
  skipped_count: number
  created_users: ManagedUser[]
  skipped_emails: string[]
}

// Training Centers
export interface PublicTrainingCenter {
  id: string
  name: string
  code: string
  logo_url: string | null
  website_url: string | null
}

export interface ManagedTrainingCenter {
  id: string
  name: string
  code: string
  description: string | null
  logo_url: string | null
  website_url: string | null
  created_at: string
}

export interface CreateTrainingCenterRequest {
  name: string
  code: string
  description?: string | null
  logo_url?: string | null
  website_url?: string | null
}

// Mockups
export interface MockupImage {
  id: string
  url: string
  alt_text: string | null
  position: number
}

export interface MockupTranslation {
  id: string
  language: Language
  name: string
  short_description: string
  description: string
}

export interface MaterialTranslation {
  id: string
  language: Language
  title: string
  description: string | null
  type: MaterialType
  url: string
}

export interface DocumentTranslation {
  id: string
  language: Language
  title: string
  description: string
  pdf_url: string
}

export interface PublicMaterial {
  id: string
  translations: MaterialTranslation[]
}

export interface DocumentItem {
  id: string
  translations: DocumentTranslation[]
}

export interface TeacherResource {
  id: string
  translations: DocumentTranslation[]
}

export interface AllowedCenter {
  id: string
  name: string
}

export interface PublicAvailabilitySlot {
  id: string
  starts_at: string
  ends_at: string
  capacity: number
  is_cancelled: boolean
  reservations_count: number
  allowed_centers: AllowedCenter[]
}

export interface ManagedAvailabilitySlot extends PublicAvailabilitySlot {
  recurrence_group: string | null
  cancellation_reason: string | null
}

export interface PublicMockupListItem {
  id: string
  slug: string
  translations: MockupTranslation[]
  training_center_name: string
  image_url: string | null
}

export interface PublicMockupDetail {
  id: string
  slug: string
  translations: MockupTranslation[]
  training_center_name: string
  images: MockupImage[]
  materials: PublicMaterial[]
  practices: DocumentItem[]
  examples: DocumentItem[]
  availability_slots: PublicAvailabilitySlot[]
}

export interface ManagedMockupSummary {
  id: string
  slug: string
  translations: MockupTranslation[]
  is_published: boolean
  training_center_name: string
  image_url: string | null
  reservations_count: number
  created_at: string
}

export interface ManagedMockupDetail {
  id: string
  slug: string
  translations: MockupTranslation[]
  virtual_machine_url: string
  vm_username: string | null
  vm_password: string | null
  is_published: boolean
  training_center_id: string
  training_center_name: string
  images: MockupImage[]
  materials: PublicMaterial[]
  practices: DocumentItem[]
  examples: DocumentItem[]
  teaching_resources: TeacherResource[]
  availability_slots: ManagedAvailabilitySlot[]
  created_at: string
}

export interface ManagedMockupInput {
  translations: { language: Language; name: string; short_description: string; description: string }[]
  virtual_machine_url?: string | null
  vm_username?: string | null
  vm_password?: string | null
  is_published: boolean
  images: { url: string; alt_text?: string | null; position?: number }[]
  materials: { translations: { language: Language; title: string; description?: string | null; type: MaterialType; url: string }[] }[]
  practices: { translations: { language: Language; title: string; description: string; pdf_url: string }[] }[]
  examples: { translations: { language: Language; title: string; description: string; pdf_url: string }[] }[]
  teaching_resources: { translations: { language: Language; title: string; description: string; pdf_url: string }[] }[]
}

export interface AdminMockupSummary {
  id: string
  slug: string
  name: string
  is_published: boolean
  training_center_name: string
  teacher_name: string
  reservations_count: number
  slots_count: number
  created_at: string
}

export interface ReservationByMockupRow {
  mockup_id: string
  mockup_name: string
  training_center_name: string
  reservation_count: number
  slot_count: number
}

export interface ReservationByCenterRow {
  center_id: string
  center_name: string
  reservation_count: number
}

export interface AdminStatistics {
  total_mockups: number
  total_reservations: number
  total_slots: number
  confirmed_reservations: number
  cancelled_reservations: number
  reservations_by_mockup: ReservationByMockupRow[]
  reservations_by_center: ReservationByCenterRow[]
}

// Availability slots
export interface CreateAvailabilitySlotRequest {
  starts_at: string
  ends_at: string
  capacity?: number
  recurrence_group?: string | null
  allowed_center_ids?: string[]
}

export interface BatchAvailabilityRequest {
  start_date: string
  end_date: string
  weekdays: number[]
  ranges: { start_time: string; end_time: string }[]
  capacity?: number
  recurrence_group?: string | null
  allowed_center_ids?: string[]
}

export interface AvailabilitySlotResponse {
  id: string
  mockup_id: string
  starts_at: string
  ends_at: string
  capacity: number
  recurrence_group: string | null
  is_cancelled: boolean
  cancellation_reason: string | null
  created_at: string
  allowed_centers: AllowedCenter[]
}

// Reservations
export interface ReservationMockupInfo {
  id: string
  slug: string
  name: string
  image_url: string | null
}

export interface ReservationSlotInfo {
  id: string
  starts_at: string
  ends_at: string
}

export interface ReservationStudentInfo {
  id: string
  first_name: string
  last_name: string
  email: string
  training_center_name: string | null
}

export interface ReservationListItem {
  id: string
  status: ReservationStatus
  cancellation_reason: string | null
  created_at: string
  mockup: ReservationMockupInfo
  slot: ReservationSlotInfo
}

export interface TeacherReservationListItem extends ReservationListItem {
  student: ReservationStudentInfo
}

// ── Missing request types ──────────────────────────────────────

export interface CreateReservationRequest {
  slot_id: string | number
}

export interface CancelSlotRequest {
  reason: string
}

export interface BulkCancelSlotsRequest {
  slot_ids: string[]
  reason: string
}

export interface ChangeUserPasswordRequest {
  new_password: string
}

