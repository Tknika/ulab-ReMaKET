export const supportedLocales = ["eu", "es", "en"] as const;

export type Locale = (typeof supportedLocales)[number];

export const defaultLocale: Locale = "es";

export const roleLabels = {
  ADMIN: "admin",
  TEACHER: "teacher",
  STUDENT: "student",
} as const;

export type UserRole = keyof typeof roleLabels;

export type ReservationStatus = "PENDING" | "CONFIRMED" | "CANCELLED";

export const localeLabels: Record<Locale, string> = {
  eu: "Euskara",
  es: "Castellano",
  en: "English",
};

export const authCookieName = "remaket_token";
export const reservationEmailQueueName = 'reservation-emails';

export type AuthUser = {
  id: string;
  firstName: string;
  lastName: string;
  email: string;
  role: UserRole;
  locale: "EU" | "ES" | "EN";
  trainingCenterId: string | null;
  trainingCenterName: string | null;
};

export type AuthResponse = {
  accessToken: string;
  user: AuthUser;
};

export type UserProfile = AuthUser;

export type UpdateProfileInput = {
  firstName: string;
  lastName: string;
  locale: 'EU' | 'ES' | 'EN';
};

export type ChangePasswordInput = {
  currentPassword: string;
  newPassword: string;
};

export type PublicTrainingCenter = {
  id: string;
  name: string;
  code: string;
  logoUrl: string | null;
  websiteUrl: string | null;
};

export type ManagedTrainingCenter = {
  id: string;
  name: string;
  code: string;
  description: string | null;
  logoUrl: string | null;
  websiteUrl: string | null;
  createdAt: string;
};

export type ManagedUser = {
  id: string;
  firstName: string;
  lastName: string;
  email: string;
  role: UserRole;
  locale: 'EU' | 'ES' | 'EN';
  isActive: boolean;
  trainingCenterId: string | null;
  trainingCenterName: string | null;
  createdAt: string;
};

export type CreateTrainingCenterInput = {
  name: string;
  code: string;
  description?: string;
  logoUrl?: string;
  websiteUrl?: string;
};

export type UpdateTrainingCenterInput = CreateTrainingCenterInput;

export type CreateManagedUserInput = {
  firstName: string;
  lastName: string;
  email: string;
  password: string;
  locale: 'EU' | 'ES' | 'EN';
  trainingCenterId?: string;
};

export type ManagedUserAdminInput = CreateManagedUserInput & {
  role: UserRole;
  isActive?: boolean;
};

export type UpdateManagedUserInput = {
  firstName: string;
  lastName: string;
  email: string;
  role: UserRole;
  locale: 'EU' | 'ES' | 'EN';
  trainingCenterId?: string;
  isActive: boolean;
};

export type ChangeManagedUserPasswordInput = {
  newPassword: string;
};

export type UpdateStudentInput = {
  firstName: string;
  lastName: string;
  email: string;
  locale: 'EU' | 'ES' | 'EN';
  isActive: boolean;
};

export type ImportStudentsCsvInput = {
  csvContent: string;
  defaultLocale?: 'EU' | 'ES' | 'EN';
};

export type ImportStudentsCsvResult = {
  createdCount: number;
  skippedCount: number;
  createdUsers: ManagedUser[];
  skippedEmails: string[];
};

export type PublicMaterial = {
  id: string;
  title: string;
  description: string | null;
  type: "PDF" | "URL" | "VIDEO";
  language: "EU" | "ES" | "EN";
  url: string;
};

export type PublicDocumentItem = {
  id: string;
  title: string;
  description: string;
  pdfUrl: string;
};

export type PublicAvailabilitySlot = {
  id: string;
  startsAt: string;
  endsAt: string;
  isCancelled: boolean;
};

export type ManagedAvailabilitySlot = {
  id: string;
  startsAt: string;
  endsAt: string;
  capacity: number;
  recurrenceGroup: string | null;
  isCancelled: boolean;
  cancellationReason: string | null;
};

export type PublicMockupListItem = {
  id: string;
  slug: string;
  name: string;
  shortDescription: string;
  trainingCenterName: string;
  imageUrl: string | null;
};

export type PublicMockupDetail = {
  id: string;
  slug: string;
  name: string;
  shortDescription: string;
  description: string;
  trainingCenterName: string;
  images: Array<{
    id: string;
    url: string;
    altText: string | null;
  }>;
  materials: PublicMaterial[];
  practices: PublicDocumentItem[];
  examples: PublicDocumentItem[];
  availabilitySlots: PublicAvailabilitySlot[];
};

export type ManagedMockupSummary = {
  id: string;
  slug: string;
  name: string;
  shortDescription: string;
  isPublished: boolean;
  trainingCenterName: string;
  imageUrl: string | null;
};

export type AdminMockupListItem = {
  id: string;
  slug: string;
  name: string;
  trainingCenterId: string;
  trainingCenterName: string;
  isPublished: boolean;
  reservationsCount: number;
  upcomingSlotsCount: number;
};

export type AdminStatisticsFilters = {
  trainingCenterId?: string;
  mockupId?: string;
  from?: string;
  to?: string;
};

export type AdminStatisticsSummary = {
  totalMockups: number;
  totalReservations: number;
  confirmedReservations: number;
  cancelledReservations: number;
  uniqueStudents: number;
  reservedHours: number;
};

export type AdminStatisticsRow = {
  mockupId: string;
  mockupName: string;
  trainingCenterName: string;
  totalReservations: number;
  confirmedReservations: number;
  cancelledReservations: number;
  uniqueStudents: number;
  reservedHours: number;
  nextReservationAt: string | null;
  lastReservationAt: string | null;
};

export type AdminStatisticsResult = {
  summary: AdminStatisticsSummary;
  rows: AdminStatisticsRow[];
};

export type ManagedMockupDetail = {
  id: string;
  slug: string;
  name: string;
  shortDescription: string;
  description: string;
  virtualMachineUrl: string;
  vmUsername: string | null;
  vmPassword: string | null;
  isPublished: boolean;
  trainingCenterId: string;
  trainingCenterName: string;
  images: Array<{
    id: string;
    url: string;
    altText: string | null;
    position: number;
  }>;
  materials: PublicMaterial[];
  practices: PublicDocumentItem[];
  examples: PublicDocumentItem[];
  availabilitySlots: ManagedAvailabilitySlot[];
};

export type ManagedMockupInput = {
  name: string;
  shortDescription: string;
  description: string;
  virtualMachineUrl: string;
  vmUsername?: string;
  vmPassword?: string;
  isPublished: boolean;
  images: Array<{
    url: string;
    altText?: string;
  }>;
  materials: Array<{
    title: string;
    description?: string;
    type: 'PDF' | 'URL' | 'VIDEO';
    language: 'EU' | 'ES' | 'EN';
    url: string;
  }>;
  practices: Array<{
    title: string;
    description: string;
    pdfUrl: string;
  }>;
  examples: Array<{
    title: string;
    description: string;
    pdfUrl: string;
  }>;
};

export type CreateAvailabilitySlotInput = {
  startsAt: string;
  endsAt: string;
  capacity?: number;
  recurrenceGroup?: string;
};

export type CancelAvailabilitySlotInput = {
  reason: string;
};

export type BulkCancelAvailabilitySlotsInput = {
  slotIds: string[];
  reason: string;
};

export type BatchAvailabilityRangeInput = {
  startTime: string;
  endTime: string;
};

export type BatchAvailabilityInput = {
  startDate: string;
  endDate: string;
  weekdays: number[];
  ranges: BatchAvailabilityRangeInput[];
  capacity?: number;
  recurrenceGroup?: string;
};

export type BatchAvailabilityResult = {
  createdCount: number;
  skippedCount: number;
  slots: ManagedAvailabilitySlot[];
};

export type CreateReservationInput = {
  slotId: string;
};

export type ReservationListItem = {
  id: string;
  status: ReservationStatus;
  cancellationReason: string | null;
  createdAt: string;
  mockup: {
    id: string;
    slug: string;
    name: string;
  };
  slot: {
    id: string;
    startsAt: string;
    endsAt: string;
    isCancelled: boolean;
    cancellationReason: string | null;
  };
};

export type TeacherReservationListItem = ReservationListItem & {
  student: {
    id: string;
    firstName: string;
    lastName: string;
    email: string;
  };
};

export type CancelReservationByTeacherInput = {
  reason: string;
};

export type BulkCancelReservationsByTeacherInput = {
  reservationIds: string[];
  reason: string;
};

export type BulkActionResult = {
  updatedCount: number;
};

export type ReservationEmailJobPayload = {
  reservationId: string;
  email: string;
  studentName: string;
  mockupName: string;
  startsAt: string;
  endsAt: string;
  type: 'reservation-start' | 'reservation-cancelled';
  cancellationReason?: string;
  virtualMachineUrl?: string;
  vmUsername?: string;
  vmPassword?: string;
};