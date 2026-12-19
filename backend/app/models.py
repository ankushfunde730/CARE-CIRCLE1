from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(160), unique=True, index=True, nullable=False)
    phone = Column(String(30), nullable=False)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(30), nullable=False, index=True)
    # Roles: elderly, family, neighbour, caregiver, doctor, admin
    relationship_label = Column(String(80), default="")
    relationship_label_hi = Column(String(80), default="")
    specialization = Column(String(120), default="")
    availability = Column(String(120), default="Available")
    preferred_language = Column(String(10), default="en")
    voice_rate = Column(String(10), default="0.95")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    elderly_profile = relationship(
        "ElderlyProfile",
        foreign_keys="ElderlyProfile.user_id",
        back_populates="user",
        uselist=False,
    )


class ElderlyProfile(Base):
    __tablename__ = "elderly_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    display_name = Column(String(120), nullable=False)
    age = Column(Integer, default=74)
    address = Column(String(255), default="Dharampeth, Nagpur, Maharashtra")
    city = Column(String(80), default="Nagpur")
    primary_contact_name = Column(String(120), default="")
    primary_contact_phone = Column(String(30), default="")
    secondary_contact_name = Column(String(120), default="")
    secondary_contact_phone = Column(String(30), default="")
    family_doctor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    preferred_hospital = Column(
        String(180), default="Orange City Hospital & Research Institute"
    )
    medical_notes = Column(Text, default="")
    emergency_priority = Column(
        String(255), default="1. Family Member  2. Ambulance 108  3. Family Doctor"
    )
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", foreign_keys=[user_id], back_populates="elderly_profile")
    family_doctor = relationship("User", foreign_keys=[family_doctor_id])


class CareConsent(Base):
    __tablename__ = "care_consents"

    id = Column(Integer, primary_key=True, index=True)
    elderly_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    member_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    can_view_medical_notes = Column(Boolean, default=False)
    can_view_emergency_contacts = Column(Boolean, default=False)
    can_view_checkins = Column(Boolean, default=False)
    can_receive_alerts = Column(Boolean, default=False)
    can_book_appointments = Column(Boolean, default=False)
    granted_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    notes = Column(String(255), default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    member = relationship("User", foreign_keys=[member_id])
    granted_by = relationship("User", foreign_keys=[granted_by_id])


class CheckIn(Base):
    __tablename__ = "check_ins"

    id = Column(Integer, primary_key=True, index=True)
    elderly_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    label = Column(String(120), nullable=False)
    label_hi = Column(String(120), default="")
    period = Column(String(30), default="morning")  # morning, afternoon, evening
    scheduled_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(30), default="pending", index=True)
    # pending, completed, missed
    completed_at = Column(DateTime(timezone=True), nullable=True)
    mood = Column(String(30), default="")
    response_note = Column(Text, default="")
    missed_alert_generated = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    elderly = relationship("User", foreign_keys=[elderly_id])


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(160), nullable=False)
    title_hi = Column(String(160), default="")
    description = Column(Text, default="")
    description_hi = Column(Text, default="")
    category = Column(String(50), default="visit")
    # visit, medication, grocery, wellness, companionship, doctor_prep
    elderly_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    assigned_to_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=False)
    due_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(40), default="Pending", index=True)
    # Pending, Accepted, In Progress, Awaiting Verification,
    # Verified Completed, Overdue, Verification Failed, Cancelled
    care_instructions = Column(Text, default="")
    care_instructions_hi = Column(Text, default="")
    requires_otp = Column(Boolean, default=True)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    verification_requested_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    verification_method = Column(String(50), default="")
    # otp_verified, family_audited_override
    verified_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    alternative_reason = Column(Text, default="")
    rejection_reason = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    elderly = relationship("User", foreign_keys=[elderly_id])
    created_by = relationship("User", foreign_keys=[created_by_id])
    assigned_to = relationship("User", foreign_keys=[assigned_to_id])
    verified_by = relationship("User", foreign_keys=[verified_by_id])


class TaskOTP(Base):
    __tablename__ = "task_otps"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False, index=True)
    otp_hash = Column(String(128), nullable=False)
    salt = Column(String(64), nullable=False)
    recipient_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    requested_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    attempts = Column(Integer, default=0)
    max_attempts = Column(Integer, default=5)
    is_used = Column(Boolean, default=False)
    invalidated = Column(Boolean, default=False)
    resend_count = Column(Integer, default=0)
    last_sent_at = Column(DateTime(timezone=True), default=utcnow)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    task = relationship("Task", foreign_keys=[task_id])


class SimulatedSMS(Base):
    """Strictly accessible only by the recipient elderly demo account."""

    __tablename__ = "simulated_sms"

    id = Column(Integer, primary_key=True, index=True)
    recipient_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=True)
    sender_label = Column(String(80), default="The Care Circle (Demo SMS)")
    phone_masked = Column(String(40), default="")
    body_en = Column(Text, nullable=False)
    body_hi = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False)
    is_otp = Column(Boolean, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    elderly_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    level = Column(String(30), default="reminder", index=True)
    # information, reminder, warning, urgent, emergency
    category = Column(String(50), default="missed_checkin")
    # missed_checkin, unverified_task, expired_otp, overdue_task,
    # emergency_request, missed_appointment, repeated_missed, verification_failed
    title = Column(String(180), nullable=False)
    title_hi = Column(String(180), default="")
    message = Column(Text, nullable=False)
    message_hi = Column(Text, default="")
    reason = Column(Text, default="")
    status = Column(String(30), default="open", index=True)
    # open, acknowledged, in_followup, resolved
    assigned_followup_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    related_entity_type = Column(String(50), default="")
    related_entity_id = Column(Integer, nullable=True)
    resolution_note = Column(Text, default="")
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    assigned_followup = relationship("User", foreign_keys=[assigned_followup_id])


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    category = Column(String(50), default="general")
    level = Column(String(30), default="information")
    title = Column(String(180), nullable=False)
    title_hi = Column(String(180), default="")
    message = Column(Text, nullable=False)
    message_hi = Column(Text, default="")
    is_read = Column(Boolean, default=False)
    related_entity_type = Column(String(50), default="")
    related_entity_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    elderly_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    booked_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    scheduled_date = Column(String(20), nullable=False)  # YYYY-MM-DD
    scheduled_time = Column(String(20), nullable=False)  # HH:MM
    reason = Column(Text, nullable=False)
    status = Column(String(30), default="Confirmed", index=True)
    # Requested, Confirmed, Rescheduled, Cancelled, Completed
    doctor_notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    elderly = relationship("User", foreign_keys=[elderly_id])
    doctor = relationship("User", foreign_keys=[doctor_id])
    booked_by = relationship("User", foreign_keys=[booked_by_id])


class EmergencyEvent(Base):
    __tablename__ = "emergency_events"

    id = Column(Integer, primary_key=True, index=True)
    elderly_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    triggered_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action_type = Column(String(60), nullable=False)
    # ambulance_108, call_family, call_doctor, hospital_lookup, sos_alert
    target_name = Column(String(140), default="")
    target_phone = Column(String(40), default="")
    confirmed = Column(Boolean, default=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AgentExecutionLog(Base):
    __tablename__ = "agent_execution_logs"

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(String(64), nullable=False, index=True)
    trigger_event = Column(String(120), default="manual_care_analysis")
    agent_name = Column(String(100), nullable=False)
    step_order = Column(Integer, default=1)
    execution_mode = Column(String(40), default="rule_based_fallback")
    status = Column(String(30), default="completed")
    decision = Column(Text, default="")
    action_taken = Column(Text, default="")
    details_json = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    actor_name = Column(String(120), default="System")
    actor_role = Column(String(40), default="system")
    action = Column(String(100), nullable=False, index=True)
    resource_type = Column(String(60), default="")
    resource_id = Column(Integer, nullable=True)
    details = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class CareAssistantActivity(Base):
    """Stores Care Assistant voice/text conversation & action logs for family visibility."""

    __tablename__ = "care_assistant_activities"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    elderly_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    transcript = Column(Text, nullable=False)
    language = Column(String(10), default="en")
    intent = Column(String(60), nullable=False, index=True)
    agent_used = Column(String(100), default="Care Assistant")
    execution_mode = Column(String(40), default="langgraph_rule_based")
    action_taken = Column(String(120), default="none")
    response_text = Column(Text, default="")
    requires_confirmation = Column(Boolean, default=False)
    confirmed = Column(Boolean, default=False)
    status = Column(String(40), default="completed")
    # completed, awaiting_confirmation, denied, fallback
    metadata_json = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    user = relationship("User", foreign_keys=[user_id])


class ResearchCache(Base):
    """Persistent cache for Olostep web search, scrape, and answer results."""

    __tablename__ = "research_cache"

    id = Column(Integer, primary_key=True, index=True)
    cache_key = Column(String(128), unique=True, nullable=False, index=True)
    query_type = Column(String(40), nullable=False, index=True)
    query = Column(Text, nullable=False)
    location = Column(String(80), default="")
    payload_json = Column(Text, nullable=False)
    source_urls_json = Column(Text, default="[]")
    credits_consumed = Column(Integer, default=0)
    retrieved_at = Column(DateTime(timezone=True), default=utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class OlostepResearchLog(Base):
    """History of Olostep external research calls visible in the Family/Admin dashboard."""

    __tablename__ = "olostep_research_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    elderly_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    agent_name = Column(String(100), nullable=False, index=True)
    research_type = Column(String(50), nullable=False, index=True)
    # hospitals, doctors, care_services, guidelines, web_search, web_scrape, web_answer
    query = Column(Text, nullable=False)
    location = Column(String(80), default="Nagpur")
    status = Column(String(40), default="success")
    # success, cached, not_configured, invalid_api_key, credits_exhausted, timeout_or_network, error
    source_count = Column(Integer, default=0)
    summary = Column(Text, default="")
    sources_json = Column(Text, default="[]")
    results_json = Column(Text, default="{}")
    error_message = Column(Text, default="")
    retrieved_at = Column(DateTime(timezone=True), default=utcnow)

    user = relationship("User", foreign_keys=[user_id])
