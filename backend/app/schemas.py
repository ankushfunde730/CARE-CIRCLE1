from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


# --- Auth ---
class LoginRequest(BaseModel):
    email: str
    password: str


class DemoLoginRequest(BaseModel):
    role: str


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str
    phone: str = Field(..., min_length=6, max_length=30)
    password: str = Field(..., min_length=6)
    role: str = "family"
    relationship_label: str = ""
    preferred_language: str = "en"


class LanguageUpdate(BaseModel):
    preferred_language: str = Field(..., pattern="^(en|hi)$")
    voice_rate: Optional[str] = None


class UserOut(BaseModel):
    id: int
    full_name: str
    email: str
    phone: str
    role: str
    relationship_label: str
    relationship_label_hi: str
    specialization: str
    availability: str
    preferred_language: str
    voice_rate: str

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Elderly Profile & Contacts ---
class ElderlyProfileUpdate(BaseModel):
    display_name: Optional[str] = None
    age: Optional[int] = None
    address: Optional[str] = None
    city: Optional[str] = None
    primary_contact_name: Optional[str] = None
    primary_contact_phone: Optional[str] = None
    secondary_contact_name: Optional[str] = None
    secondary_contact_phone: Optional[str] = None
    family_doctor_id: Optional[int] = None
    preferred_hospital: Optional[str] = None
    medical_notes: Optional[str] = None
    emergency_priority: Optional[str] = None


# --- Consent ---
class ConsentUpdate(BaseModel):
    can_view_medical_notes: bool
    can_view_emergency_contacts: bool
    can_view_checkins: bool
    can_receive_alerts: bool
    can_book_appointments: bool
    notes: str = ""


# --- Check-ins ---
class CheckInRespond(BaseModel):
    mood: str = "good"
    response_note: str = ""


class CheckInCreate(BaseModel):
    label: str
    label_hi: str = ""
    period: str = "morning"
    scheduled_at: datetime


# --- Tasks ---
class TaskCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    title_hi: str = ""
    description: str = ""
    description_hi: str = ""
    category: str = "visit"
    assigned_to_id: int
    scheduled_at: datetime
    due_at: datetime
    care_instructions: str = ""
    care_instructions_hi: str = ""
    requires_otp: bool = True


class TaskRejectRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=300)


class OTPVerifyRequest(BaseModel):
    otp_code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


class AlternativeVerifyRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)
    verification_method: str = Field(default="phone_confirmed_by_family")


# --- Alerts ---
class AlertAcknowledge(BaseModel):
    resolution_note: str = ""


class AlertFollowUpAssign(BaseModel):
    assigned_followup_id: int
    note: str = ""


# --- Emergency ---
class EmergencyTriggerRequest(BaseModel):
    action_type: str
    target_name: str = ""
    target_phone: str = ""
    confirmed: bool = True
    notes: str = ""


# --- Appointments ---
class AppointmentCreate(BaseModel):
    doctor_id: int
    scheduled_date: str
    scheduled_time: str
    reason: str = Field(..., min_length=3, max_length=400)


class AppointmentStatusUpdate(BaseModel):
    status: str
    scheduled_date: Optional[str] = None
    scheduled_time: Optional[str] = None
    doctor_notes: Optional[str] = None


# --- Voice / Care Assistant ---
class VoiceCommandRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=500)
    language: str = "en"
    confirmed: bool = False
    pending_intent: Optional[str] = None
    pending_payload: Optional[dict[str, Any]] = None
    location: Optional[str] = None


# --- Olostep Research ---
class ResearchHospitalRequest(BaseModel):
    city: str = Field(default="Nagpur", min_length=2, max_length=80)
    query_extra: str = Field(default="", max_length=160)
    force_refresh: bool = False


class ResearchDoctorRequest(BaseModel):
    specialty: str = Field(default="geriatric medicine physician", min_length=2, max_length=120)
    city: str = Field(default="Nagpur", min_length=2, max_length=80)
    force_refresh: bool = False


class ResearchCareServiceRequest(BaseModel):
    service_type: str = Field(default="elderly care home care physiotherapy", min_length=2, max_length=140)
    city: str = Field(default="Nagpur", min_length=2, max_length=80)
    force_refresh: bool = False


class ResearchGuidelinesRequest(BaseModel):
    topic: str = Field(default="India senior citizen helpline elderly welfare guidelines", min_length=3, max_length=220)
    force_refresh: bool = False


class ResearchScrapeRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=500)
    force_refresh: bool = False


# --- Agents ---
class AgentRunRequest(BaseModel):
    trigger_event: str = "manual_care_analysis"
    focus_entity_id: Optional[int] = None


class GenericMessage(BaseModel):
    message: str
    data: Optional[dict[str, Any]] = None
