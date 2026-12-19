from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from .models import (
    AgentExecutionLog,
    Alert,
    Appointment,
    AuditLog,
    CareAssistantActivity,
    CareConsent,
    CheckIn,
    ElderlyProfile,
    EmergencyEvent,
    Notification,
    OlostepResearchLog,
    ResearchCache,
    SimulatedSMS,
    Task,
    TaskOTP,
    User,
)
from .security import hash_password, log_audit, mask_phone


DEMO_PASSWORD = "CareCircle@123"


def get_primary_elderly(db: Session) -> User | None:
    return db.query(User).filter(User.role == "elderly").order_by(User.id.asc()).first()


def seed_demo_data(db: Session, force_reset: bool = False):
    """Seeds fictional Nagpur demo data if DB is empty, or resets completely when force_reset=True."""
    if not force_reset and db.query(User).count() > 0:
        return

    if force_reset:
        for model in (
            OlostepResearchLog,
            ResearchCache,
            CareAssistantActivity,
            AgentExecutionLog,
            AuditLog,
            EmergencyEvent,
            Appointment,
            Notification,
            Alert,
            SimulatedSMS,
            TaskOTP,
            Task,
            CheckIn,
            CareConsent,
            ElderlyProfile,
            User,
        ):
            db.query(model).delete()
        db.commit()

    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    pw_hash = hash_password(DEMO_PASSWORD)

    elderly = User(
        full_name="Mr Rajesh Rao",
        email="rajesh@carecircle.demo",
        phone="+91-98230-00101",
        password_hash=pw_hash,
        role="elderly",
        relationship_label="Resident",
        relationship_label_hi="वरिष्ठ सदस्य",
        availability="At Home",
        preferred_language="en",
        voice_rate="0.90",
    )
    family = User(
        full_name="Mrs Anjali Rao",
        email="anjali@carecircle.demo",
        phone="+91-98230-00202",
        password_hash=pw_hash,
        role="family",
        relationship_label="Daughter (Primary Coordinator)",
        relationship_label_hi="बेटी (मुख्य समन्वयक)",
        availability="Available by phone",
        preferred_language="en",
    )
    neighbour = User(
        full_name="Mr Amit Sharma",
        email="amit@carecircle.demo",
        phone="+91-98230-00303",
        password_hash=pw_hash,
        role="neighbour",
        relationship_label="Neighbour (Flat 2B)",
        relationship_label_hi="पड़ोसी (फ्लैट 2B)",
        availability="Evenings & Weekends",
        preferred_language="en",
    )
    caregiver = User(
        full_name="Mrs Sunita Patil",
        email="sunita@carecircle.demo",
        phone="+91-98230-00404",
        password_hash=pw_hash,
        role="caregiver",
        relationship_label="Trained Home Caregiver",
        relationship_label_hi="प्रशिक्षित देखभालकर्ता",
        availability="Mon–Sat, 8 AM – 6 PM",
        preferred_language="hi",
    )
    doctor = User(
        full_name="Dr. Meera Deshmukh",
        email="meera@carecircle.demo",
        phone="+91-712-2238400",
        password_hash=pw_hash,
        role="doctor",
        relationship_label="Family Physician",
        relationship_label_hi="पारिवारिक डॉक्टर",
        specialization="Geriatric & Internal Medicine, MD",
        availability="Mon–Sat, 10 AM – 1 PM & 5 PM – 7 PM",
        preferred_language="en",
    )
    admin = User(
        full_name="Care Circle Admin",
        email="admin@carecircle.demo",
        phone="+91-712-2000100",
        password_hash=pw_hash,
        role="admin",
        relationship_label="Platform Administrator",
        relationship_label_hi="प्लेटफ़ॉर्म व्यवस्थापक",
        availability="24/7 Operations",
        preferred_language="en",
    )

    db.add_all([elderly, family, neighbour, caregiver, doctor, admin])
    db.flush()

    profile = ElderlyProfile(
        user_id=elderly.id,
        display_name="Mr Rajesh Rao",
        age=74,
        address="Plot 14, Dharampeth Extension, Nagpur, Maharashtra 440010",
        city="Nagpur",
        primary_contact_name="Mrs Anjali Rao (Daughter)",
        primary_contact_phone="+91-98230-00202",
        secondary_contact_name="Mr Amit Sharma (Neighbour)",
        secondary_contact_phone="+91-98230-00303",
        family_doctor_id=doctor.id,
        preferred_hospital="Orange City Hospital & Research Institute (OCHRI)",
        medical_notes=(
            "Demo medical record: Mild hypertension (managed with morning tablet). "
            "Type 2 diabetes (diet-controlled, periodic HbA1c review). "
            "No known drug allergies. Uses reading glasses and prefers warm water in the morning."
        ),
        emergency_priority="1. Mrs Anjali Rao (Daughter)  →  2. Ambulance 108  →  3. Dr. Meera Deshmukh",
    )
    db.add(profile)

    # Privacy & consent matrix — notice neighbour has NO medical notes access!
    db.add_all(
        [
            CareConsent(
                elderly_id=elderly.id,
                member_id=family.id,
                can_view_medical_notes=True,
                can_view_emergency_contacts=True,
                can_view_checkins=True,
                can_receive_alerts=True,
                can_book_appointments=True,
                granted_by_id=elderly.id,
                notes="Primary family coordinator with full authorised access.",
            ),
            CareConsent(
                elderly_id=elderly.id,
                member_id=neighbour.id,
                can_view_medical_notes=False,
                can_view_emergency_contacts=False,
                can_view_checkins=False,
                can_receive_alerts=False,
                can_book_appointments=False,
                granted_by_id=family.id,
                notes="Neighbour sees only assigned visit tasks; private medical notes strictly blocked.",
            ),
            CareConsent(
                elderly_id=elderly.id,
                member_id=caregiver.id,
                can_view_medical_notes=False,
                can_view_emergency_contacts=True,
                can_view_checkins=True,
                can_receive_alerts=True,
                can_book_appointments=False,
                granted_by_id=family.id,
                notes="Caregiver receives care task instructions and emergency contact number only.",
            ),
            CareConsent(
                elderly_id=elderly.id,
                member_id=doctor.id,
                can_view_medical_notes=True,
                can_view_emergency_contacts=True,
                can_view_checkins=True,
                can_receive_alerts=False,
                can_book_appointments=True,
                granted_by_id=elderly.id,
                notes="Authorised family physician for appointments and clinical review.",
            ),
        ]
    )

    # Check-ins: missed morning check-in, pending afternoon & evening
    ci_morning = CheckIn(
        elderly_id=elderly.id,
        label="Morning Check-in",
        label_hi="सुबह का चेक-इन",
        period="morning",
        scheduled_at=now - timedelta(hours=3),
        status="missed",
        missed_alert_generated=True,
    )
    ci_afternoon = CheckIn(
        elderly_id=elderly.id,
        label="Afternoon Wellness Check-in",
        label_hi="दोपहर का हालचाल चेक-इन",
        period="afternoon",
        scheduled_at=now + timedelta(hours=2),
        status="pending",
    )
    ci_evening = CheckIn(
        elderly_id=elderly.id,
        label="Evening Check-in",
        label_hi="शाम का चेक-इन",
        period="evening",
        scheduled_at=now + timedelta(hours=6),
        status="pending",
    )
    ci_yesterday = CheckIn(
        elderly_id=elderly.id,
        label="Yesterday Evening Check-in",
        label_hi="कल शाम का चेक-इन",
        period="evening",
        scheduled_at=today_start - timedelta(hours=4),
        status="completed",
        completed_at=today_start - timedelta(hours=3, minutes=45),
        mood="good",
        response_note="Had dinner and took a short balcony walk.",
    )
    db.add_all([ci_yesterday, ci_morning, ci_afternoon, ci_evening])
    db.flush()

    # Tasks covering full workflow for the hackathon jury demo
    task_neighbour_visit = Task(
        title="Afternoon Visit & Tea Check-in",
        title_hi="दोपहर की मुलाकात और चाय",
        description="Drop by Mr Rajesh Rao's home, check comfort, chat for 15 minutes, and bring fresh fruit.",
        description_hi="राजेश राव जी के घर जाकर उनका हालचाल लें और ताजे फल पहुँचाएँ।",
        category="visit",
        elderly_id=elderly.id,
        created_by_id=family.id,
        assigned_to_id=neighbour.id,
        scheduled_at=now + timedelta(minutes=15),
        due_at=now + timedelta(hours=4),
        status="Accepted",
        care_instructions="Ring the doorbell gently twice. Do not request OTP until visit is complete.",
        care_instructions_hi="घंटी दो बार धीरे से बजाएँ। मुलाकात पूरी होने पर ही ओटीपी पुष्टि मांगें।",
        requires_otp=True,
        accepted_at=now - timedelta(hours=1),
    )
    task_caregiver_pending = Task(
        title="Evening Blood Pressure & Meal Prep",
        title_hi="शाम का ब्लड प्रेशर और भोजन तैयारी",
        description="Prepare light dinner (dal-khichdi) and assist with evening routine.",
        description_hi="हल्का रात्रि भोजन (दाल-खिचड़ी) तैयार करें और शाम की दिनचर्या में मदद करें।",
        category="wellness",
        elderly_id=elderly.id,
        created_by_id=family.id,
        assigned_to_id=caregiver.id,
        scheduled_at=now + timedelta(hours=3),
        due_at=now + timedelta(hours=7),
        status="Pending",
        care_instructions="Low-salt dinner preferred. Ask Mr Rajesh to enter OTP before leaving.",
        care_instructions_hi="कम नमक वाला भोजन बनाएं। जाने से पहले ओटीपी पुष्टि करवाएँ।",
        requires_otp=True,
    )
    task_overdue = Task(
        title="Morning Pharmacy Refill Drop-off",
        title_hi="सुबह की दवाइयों की डिलीवरी",
        description="Deliver prescribed weekly tablet organizer refill from Dharampeth pharmacy.",
        description_hi="धरमपेठ मेडिकल से साप्ताहिक दवाइयों की रीफिल पहुँचाएँ।",
        category="medication",
        elderly_id=elderly.id,
        created_by_id=family.id,
        assigned_to_id=caregiver.id,
        scheduled_at=now - timedelta(hours=5),
        due_at=now - timedelta(hours=2),
        status="Overdue",
        care_instructions="Hand medicine pouch directly to Mr Rajesh Rao and verify with OTP.",
        care_instructions_hi="दवाई का पैकेट सीधे राजेश राव जी को दें और ओटीपी से पुष्टि करें।",
        requires_otp=True,
        accepted_at=now - timedelta(hours=6),
    )
    task_verified = Task(
        title="Fresh Grocery & Milk Delivery",
        title_hi="ताज़ी सब्ज़ी और दूध की डिलीवरी",
        description="Pick up milk, bananas, and whole-wheat bread from local store.",
        description_hi="पास की दुकान से दूध, केले और ब्राउन ब्रेड लाकर दें।",
        category="grocery",
        elderly_id=elderly.id,
        created_by_id=family.id,
        assigned_to_id=neighbour.id,
        scheduled_at=now - timedelta(days=1, hours=3),
        due_at=now - timedelta(days=1, hours=1),
        status="Verified Completed",
        care_instructions="Keep milk inside the refrigerator.",
        care_instructions_hi="दूध को फ्रिज में रख दें।",
        requires_otp=True,
        accepted_at=now - timedelta(days=1, hours=4),
        started_at=now - timedelta(days=1, hours=3),
        verification_requested_at=now - timedelta(days=1, hours=2),
        completed_at=now - timedelta(days=1, hours=1, minutes=55),
        verification_method="otp_verified",
        verified_by_id=elderly.id,
    )
    db.add_all([task_neighbour_visit, task_caregiver_pending, task_overdue, task_verified])
    db.flush()

    # Initial Alerts
    al_missed = Alert(
        elderly_id=elderly.id,
        level="reminder",
        category="missed_checkin",
        title="Missed check-in: Morning Check-in",
        title_hi="चेक-इन छूट गया: सुबह का चेक-इन",
        message="Your scheduled morning check-in has not been completed. Would you like to check in now or contact your family? (This is NOT automatically a medical emergency.)",
        message_hi="आपका सुबह का चेक-इन अभी बाकी है। क्या आप अभी चेक-इन करना चाहते हैं या अपने परिवार से बात करना चाहते हैं? (यह अपने-आप मेडिकल इमरजेंसी नहीं है।)",
        reason="Morning check-in passed scheduled window without response. Human confirmation advised.",
        status="open",
        related_entity_type="check_in",
        related_entity_id=ci_morning.id,
    )
    al_overdue = Alert(
        elderly_id=elderly.id,
        level="warning",
        category="overdue_task",
        title="Overdue responsibility: Morning Pharmacy Refill Drop-off",
        title_hi="देर से चल रहा कार्य: सुबह की दवाइयों की डिलीवरी",
        message="Caregiver Mrs Sunita Patil has not yet completed or requested OTP verification for the morning pharmacy refill.",
        message_hi="सुनीता पाटिल द्वारा सुबह की दवाइयों की डिलीवरी अभी तक सत्यापित नहीं की गई है।",
        reason="Due time elapsed 2 hours ago while task status remained Accepted/Overdue.",
        status="open",
        related_entity_type="task",
        related_entity_id=task_overdue.id,
    )
    db.add_all([al_missed, al_overdue])

    # Upcoming sample doctor appointment
    appt_date = (now + timedelta(days=2)).strftime("%Y-%m-%d")
    db.add(
        Appointment(
            elderly_id=elderly.id,
            doctor_id=doctor.id,
            booked_by_id=family.id,
            scheduled_date=appt_date,
            scheduled_time="10:30",
            reason="Routine blood pressure & quarterly diabetes check-up",
            status="Confirmed",
            doctor_notes="Bring latest home BP log notebook.",
        )
    )

    # Notifications
    db.add_all(
        [
            Notification(
                user_id=family.id,
                category="alert",
                level="reminder",
                title="Morning check-in pending",
                title_hi="सुबह का चेक-इन बाकी है",
                message="Mr Rajesh Rao has not completed today's morning check-in. Consider a friendly call.",
                message_hi="राजेश राव जी का सुबह का चेक-इन अभी बाकी है। कृपया फोन करके बात करें।",
                related_entity_type="alert",
                related_entity_id=al_missed.id,
            ),
            Notification(
                user_id=family.id,
                category="verification",
                level="information",
                title="Yesterday's grocery visit verified",
                title_hi="कल की किराना डिलीवरी सत्यापित हुई",
                message="Mr Rajesh Rao confirmed 'Fresh Grocery & Milk Delivery' by Mr Amit Sharma via OTP.",
                message_hi="राजेश राव जी ने ओटीपी द्वारा अमित शर्मा के काम की पुष्टि की।",
                related_entity_type="task",
                related_entity_id=task_verified.id,
            ),
            Notification(
                user_id=elderly.id,
                category="task",
                level="information",
                title="Your neighbour Amit is visiting today",
                title_hi="आपके पड़ोसी अमित आज मिलने आएंगे",
                message="Your daughter scheduled a visit from Mr Amit Sharma today.",
                message_hi="आपकी बेटी ने आज अमित शर्मा जी की मुलाकात तय की है।",
                related_entity_type="task",
                related_entity_id=task_neighbour_visit.id,
            ),
            Notification(
                user_id=neighbour.id,
                category="task",
                level="information",
                title="Upcoming task: Afternoon Visit & Tea Check-in",
                title_hi="आगामी कार्य: दोपहर की मुलाकात और चाय",
                message="When your visit is finished, tap 'Request Completion Verification' to send an OTP to Mr Rajesh.",
                message_hi="मुलाकात पूरी होने पर 'पूर्णता पुष्टि का अनुरोध करें' बटन दबाएँ।",
                related_entity_type="task",
                related_entity_id=task_neighbour_visit.id,
            ),
        ]
    )

    # Demo simulated SMS welcome for elderly ONLY
    db.add(
        SimulatedSMS(
            recipient_user_id=elderly.id,
            sender_label="The Care Circle (Demo SMS)",
            phone_masked=mask_phone(elderly.phone),
            body_en="[DEMO SMS] Welcome to The Care Circle! Verification OTPs for neighbour and caregiver visits will appear safely here.",
            body_hi="[डेमो एसएमएस] द केयर सर्कल में आपका स्वागत है! पड़ोसी या देखभालकर्ता के काम की पुष्टि के ओटीपी यहाँ दिखाई देंगे।",
            is_otp=False,
        )
    )

    log_audit(
        db,
        actor=admin,
        action="DEMO_DATA_SEEDED",
        resource_type="system",
        details="Seeded fictional Nagpur care circle demo dataset (Mr Rajesh Rao, Mrs Anjali Rao, Mr Amit Sharma, Mrs Sunita Patil, Dr. Meera Deshmukh).",
    )
    db.commit()

    # Run one real initial LangGraph workflow so Care Intelligence starts with authentic logs
    try:
        from .agents.graph import run_care_intelligence_workflow
        run_care_intelligence_workflow(
            db,
            elderly_id=elderly.id,
            trigger_event="initial_demo_seed_analysis",
        )
    except Exception:
        db.rollback()
