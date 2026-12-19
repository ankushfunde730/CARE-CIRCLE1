export type UserRole =
  | "elderly"
  | "family"
  | "neighbour"
  | "caregiver"
  | "doctor"
  | "admin";

export interface User {
  id: number;
  full_name: string;
  email: string;
  phone: string;
  role: UserRole;
  relationship_label: string;
  relationship_label_hi: string;
  specialization: string;
  availability: string;
  preferred_language: "en" | "hi";
  voice_rate: string;
}

export interface ElderlyProfile {
  id: number;
  user_id: number;
  display_name: string;
  age: number;
  address: string;
  city: string;
  primary_contact_name: string;
  primary_contact_phone: string;
  secondary_contact_name: string;
  secondary_contact_phone: string;
  preferred_hospital: string;
  emergency_priority: string;
  medical_notes: string | null;
  medical_notes_restricted: boolean;
  family_doctor: {
    id: number;
    full_name: string;
    phone: string;
    specialization: string;
    availability: string;
  } | null;
}

export interface CareMember {
  id: number;
  full_name: string;
  email: string;
  phone: string;
  role: UserRole;
  relationship_label: string;
  relationship_label_hi: string;
  specialization: string;
  availability: string;
  assigned_task_count: number;
  accepted_task_count: number;
  permissions: {
    can_view_medical_notes: boolean;
    can_view_emergency_contacts: boolean;
    can_view_checkins: boolean;
    can_receive_alerts: boolean;
    can_book_appointments: boolean;
    notes: string;
  } | null;
}

export interface CheckIn {
  id: number;
  elderly_id: number;
  label: string;
  label_hi: string;
  period: string;
  scheduled_at: string;
  status: "pending" | "completed" | "missed";
  completed_at: string | null;
  mood: string;
  response_note: string;
}

export interface TaskOTPStatus {
  expires_at: string;
  is_expired: boolean;
  is_used: boolean;
  invalidated: boolean;
  attempts: number;
  max_attempts: number;
  resend_count: number;
}

export interface CareTask {
  id: number;
  title: string;
  title_hi: string;
  description: string;
  description_hi: string;
  category: string;
  elderly_id: number;
  elderly_name: string;
  created_by_id: number;
  assigned_to_id: number;
  assigned_to_name: string;
  assigned_to_role: string;
  scheduled_at: string;
  due_at: string;
  status:
    | "Pending"
    | "Accepted"
    | "In Progress"
    | "Awaiting Verification"
    | "Verified Completed"
    | "Overdue"
    | "Verification Failed"
    | "Cancelled";
  care_instructions: string;
  care_instructions_hi: string;
  requires_otp: boolean;
  accepted_at: string | null;
  started_at: string | null;
  verification_requested_at: string | null;
  completed_at: string | null;
  verification_method: string;
  verified_by_name: string | null;
  alternative_reason: string;
  rejection_reason: string;
  otp_status: TaskOTPStatus | null;
}

export interface SimulatedSMS {
  id: number;
  task_id: number | null;
  sender_label: string;
  phone_masked: string;
  body_en: string;
  body_hi: string;
  is_read: boolean;
  is_otp: boolean;
  expires_at: string | null;
  created_at: string;
}

export interface CareAlert {
  id: number;
  elderly_id: number;
  level: "information" | "reminder" | "warning" | "urgent" | "emergency";
  category: string;
  title: string;
  title_hi: string;
  message: string;
  message_hi: string;
  reason: string;
  status: "open" | "acknowledged" | "in_followup" | "resolved";
  assigned_followup_id: number | null;
  assigned_followup_name: string | null;
  related_entity_type: string;
  related_entity_id: number | null;
  resolution_note: string;
  resolved_at: string | null;
  created_at: string;
}

export interface AppNotification {
  id: number;
  category: string;
  level: string;
  title: string;
  title_hi: string;
  message: string;
  message_hi: string;
  is_read: boolean;
  related_entity_type: string;
  related_entity_id: number | null;
  created_at: string;
}

export interface Appointment {
  id: number;
  elderly_id: number;
  elderly_name: string;
  doctor_id: number;
  doctor_name: string;
  doctor_phone: string;
  doctor_specialization: string;
  booked_by_name: string;
  scheduled_date: string;
  scheduled_time: string;
  reason: string;
  status: "Requested" | "Confirmed" | "Rescheduled" | "Cancelled" | "Completed";
  doctor_notes: string;
  created_at: string;
}

export interface Hospital {
  id: string;
  name: string;
  name_hi: string;
  address: string;
  phone: string;
  alt_phone?: string;
  type: string;
  lat?: number;
  lng?: number;
  source: string;
  source_url?: string;
  is_official?: boolean;
  snippet?: string;
  missing_fields?: string[];
  maps_url: string;
  directions_url: string;
  retrieved_at?: string;
}

export interface AssistantSource {
  title?: string;
  url: string;
  is_official?: boolean;
  snippet?: string;
}

export interface CareAssistantResponse {
  intent: string;
  legacy_intent?: string;
  requires_confirmation: boolean;
  pending_action?: string | null;
  action: string;
  language: "en" | "hi";
  spoken_text: string;
  confirm_label?: string;
  cancel_label?: string;
  response_type: string;
  agent_used?: string;
  execution_mode?: string;
  sources?: AssistantSource[];
  retrieved_at?: string | null;
  source_mode?: string | null;
  disclaimer?: string | null;
  data?: Record<string, any>;
  activity_id?: number | null;
}

export interface CareAssistantActivityItem {
  id: number;
  user_id: number;
  user_name: string;
  transcript: string;
  language: string;
  intent: string;
  agent_used: string;
  execution_mode: string;
  action_taken: string;
  response_text: string;
  requires_confirmation: boolean;
  confirmed: boolean;
  status: string;
  created_at: string;
}

export interface EmergencyEventItem {
  id: number;
  action_type: string;
  triggered_by_name: string;
  target_name: string;
  target_phone: string;
  confirmed: boolean;
  call_status: string;
  notes: string;
  created_at: string;
}

export interface OlostepResearchLogItem {
  id: number;
  requested_by: string;
  agent_name: string;
  research_type: string;
  query: string;
  location: string;
  status: string;
  source_count: number;
  summary: string;
  sources: AssistantSource[];
  results: Record<string, any>;
  error_message: string;
  retrieved_at: string;
}

export interface DoctorConflictCheck {
  found: boolean;
  is_free: boolean;
  doctor_id?: number;
  doctor_name?: string;
  date?: string;
  time?: string;
  conflict_status?: string | null;
  conflict_with_self?: boolean;
  next_available_date?: string;
  next_available_slots: string[];
  message: string;
  message_en?: string;
  message_hi?: string;
}

export interface AgentLog {
  id: number;
  run_id: string;
  trigger_event: string;
  agent_name: string;
  step_order: number;
  execution_mode: string;
  status: string;
  decision: string;
  action_taken: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AgentCatalogItem {
  key: string;
  name: string;
  name_hi: string;
  description: string;
  olostep_connected?: boolean;
  olostep_capabilities?: string[];
}

export interface DailyReport {
  generated_at: string;
  elderly_name: string;
  city: string;
  check_ins: {
    total: number;
    completed: number;
    missed: number;
    pending: number;
  };
  tasks: {
    assigned: number;
    accepted: number;
    verified_completed: number;
    pending_verification: number;
    overdue: number;
    verification_failed: number;
    by_status: Record<string, number>;
  };
  alerts: {
    total: number;
    open: number;
    urgent_or_emergency: number;
    emergency_events_logged: number;
  };
  appointments: Array<{
    id: number;
    scheduled_date: string;
    scheduled_time: string;
    reason: string;
    status: string;
  }>;
  recommended_actions: string[];
}

export interface AuditLog {
  id: number;
  actor_name: string;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: number | null;
  details: string;
  created_at: string;
}
