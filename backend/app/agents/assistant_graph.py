"""
LangGraph-powered conversational Care Assistant engine for The Care Circle.

Graph pipeline:
  START -> recognize_intent -> check_permissions -> execute_action -> record_activity -> END

Supports English, Hindi (Devanagari), and common Hinglish voice/text requests.
Uses OpenAI LLM ONLY when OPENAI_API_KEY is configured and always enforces
deterministic backend permissions, OTP rules, database-backed truth, and
confirmation gates for sensitive actions.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (
    Alert,
    Appointment,
    CareAssistantActivity,
    CheckIn,
    ElderlyProfile,
    EmergencyEvent,
    Task,
    User,
)
from ..security import log_audit
from ..seed import get_primary_elderly
from ..services.appointment_service import (
    DEMO_TIME_SLOTS,
    book_appointment_checked,
    check_doctor_slot_conflict,
    get_doctor_day_availability,
    normalize_time_str,
)
from ..services.notification_service import create_notification, emit_ws_safely
from services.olostep_service import (
    answer_question,
    discover_care_services,
    discover_doctors,
    discover_hospitals,
    is_olostep_configured,
    research_elderly_guidelines,
)

SUPPORTED_INTENTS = {
    "CALL_AMBULANCE",
    "CALL_FAMILY",
    "CALL_DOCTOR",
    "CALL_CAREGIVER",
    "FIND_HOSPITAL",
    "FIND_DOCTOR",
    "FIND_CARE_SERVICE",
    "CARE_GUIDELINES",
    "CHECK_DAILY_TASKS",
    "CHECK_IN",
    "CHECK_APPOINTMENT",
    "BOOK_APPOINTMENT",
    "TASK_STATUS",
    "MEDICINE_REMINDER",
    "OTP_VERIFICATION",
    "PLATFORM_HELP",
    "REQUEST_HELP",
    "GENERAL_CONVERSATION",
}

LEGACY_INTENT_MAP = {
    "CALL_AMBULANCE": "emergency_help",
    "REQUEST_HELP": "emergency_help",
    "CALL_FAMILY": "call_family",
    "CALL_DOCTOR": "call_doctor",
    "CALL_CAREGIVER": "call_caregiver",
    "CHECK_APPOINTMENT": "doctor_appointment",
    "BOOK_APPOINTMENT": "book_appointment",
    "CHECK_DAILY_TASKS": "today_tasks",
    "TASK_STATUS": "task_status",
    "CHECK_IN": "checkin_status",
    "OTP_VERIFICATION": "otp_verification",
    "PLATFORM_HELP": "platform_help",
    "FIND_HOSPITAL": "find_hospital",
    "FIND_DOCTOR": "find_doctor",
    "FIND_CARE_SERVICE": "find_care_service",
    "CARE_GUIDELINES": "care_guidelines",
    "MEDICINE_REMINDER": "medicine_reminder",
    "GENERAL_CONVERSATION": "greeting",
}

STATUS_LABELS_HI = {
    "Pending": "अभी शुरू नहीं हुआ (Pending)",
    "Accepted": "स्वीकार किया गया है (Accepted)",
    "In Progress": "अभी चल रहा है (In Progress)",
    "Awaiting Verification": "आपकी ओटीपी पुष्टि का इंतज़ार है — अभी पूरा सत्यापित नहीं हुआ है",
    "Verified Completed": "आपकी पुष्टि के बाद पूरा सत्यापित हो चुका है",
    "Overdue": "समय निकल चुका है (Overdue)",
    "Verification Failed": "ओटीपी पुष्टि पूरी नहीं हुई (Verification Failed)",
    "Cancelled": "रद्द कर दिया गया है",
}

CITY_ALIASES = {
    "nagpur": "Nagpur",
    "नागपुर": "Nagpur",
    "mumbai": "Mumbai",
    "मुंबई": "Mumbai",
    "pune": "Pune",
    "पुणे": "Pune",
    "delhi": "Delhi",
    "दिल्ली": "Delhi",
    "nashik": "Nashik",
    "नासिक": "Nashik",
    "hyderabad": "Hyderabad",
    "हैदराबाद": "Hyderabad",
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "बेंगलुरु": "Bengaluru",
    "chennai": "Chennai",
    "चेन्नई": "Chennai",
    "wardha": "Wardha",
    "वर्धा": "Wardha",
    "amravati": "Amravati",
    "अमरावती": "Amravati",
}


class AssistantState(TypedDict, total=False):
    transcript: str
    language: str
    confirmed: bool
    pending_intent: str | None
    pending_payload: dict[str, Any] | None
    location: str | None
    execution_mode: str
    intent: str
    extracted: dict[str, Any]
    permitted: bool
    permission_error: str
    agent_used: str
    requires_confirmation: bool
    pending_action: str | None
    action: str
    spoken_text: str
    confirm_label: str
    cancel_label: str
    response_type: str
    data: dict[str, Any]
    sources: list[dict[str, Any]]
    retrieved_at: str | None
    source_mode: str | None
    disclaimer: str | None
    activity_id: int | None
    activity_status: str


def _contains_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


def _matches(text: str, phrases: list[str]) -> bool:
    return any(p in text for p in phrases)


def _extract_city(text: str, default_city: str) -> str:
    lower = text.lower()
    for token, canonical in CITY_ALIASES.items():
        if token in lower:
            return canonical
    m = re.search(r"\bin\s+([a-zA-Z]{3,24})\b", text)
    if m:
        candidate = m.group(1).strip()
        if candidate.lower() not in ("the", "my", "this", "today", "tomorrow", "area", "hindi", "english"):
            return candidate.title()
    return default_city or "Nagpur"


def _extract_date_time(text: str) -> tuple[str | None, str | None]:
    lower = text.lower()
    now_local = datetime.now()
    date_str: str | None = None

    # Explicit YYYY-MM-DD
    iso = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", lower)
    if iso:
        date_str = iso.group(1)
    elif _matches(lower, ["day after tomorrow", "परसों", "parso"]):
        date_str = (now_local + timedelta(days=2)).strftime("%Y-%m-%d")
    elif _matches(lower, ["tomorrow", "कल", "kal"]):
        date_str = (now_local + timedelta(days=1)).strftime("%Y-%m-%d")
    elif _matches(lower, ["today", "आज", "aaj"]):
        date_str = now_local.strftime("%Y-%m-%d")

    time_str: str | None = None
    # e.g. 10:30 am, 17:00, 5:30 pm
    t_match = re.search(r"\b(\d{1,2})[:.](\d{2})\s*(am|pm|a\.m\.|p\.m\.)?\b", lower)
    if t_match:
        hour = int(t_match.group(1))
        minute = int(t_match.group(2))
        mer = (t_match.group(3) or "").replace(".", "")
        if mer == "pm" and hour < 12:
            hour += 12
        elif mer == "am" and hour == 12:
            hour = 0
        elif not mer and _matches(lower, ["evening", "शाम", "afternoon", "दोपहर"]) and 1 <= hour <= 8:
            hour += 12
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            time_str = f"{hour:02d}:{minute:02d}"
    else:
        # e.g. "5 pm", "10 am", "10 बजे", "शाम 5 बजे"
        h_match = re.search(r"\b(\d{1,2})\s*(am|pm|बजे|baje)\b", lower)
        if h_match:
            hour = int(h_match.group(1))
            tok = h_match.group(2)
            if tok == "pm" and hour < 12:
                hour += 12
            elif tok == "am" and hour == 12:
                hour = 0
            elif tok in ("बजे", "baje") and _matches(lower, ["शाम", "दोपहर", "evening", "afternoon"]) and 1 <= hour <= 8:
                hour += 12
            if 0 <= hour <= 23:
                time_str = f"{hour:02d}:00"

    return date_str, time_str


def _extract_specialty(text: str) -> str:
    lower = text.lower()
    mapping = {
        "cardiolog": "cardiologist",
        "heart": "cardiologist",
        "हृदय": "cardiologist",
        "दिल": "cardiologist",
        "ortho": "orthopaedic doctor",
        "bone": "orthopaedic doctor",
        "knee": "orthopaedic doctor",
        "हड्डी": "orthopaedic doctor",
        "घुटन": "orthopaedic doctor",
        "eye": "ophthalmologist",
        "आँख": "ophthalmologist",
        "dent": "dentist",
        "दांत": "dentist",
        "physio": "physiotherapist",
        "फिजियो": "physiotherapist",
        "neuro": "neurologist",
        "geriatric": "geriatric physician",
        "diabet": "diabetologist",
        "sugar": "diabetologist",
        "शुगर": "diabetologist",
    }
    for k, v in mapping.items():
        if k in lower:
            return v
    return "geriatric medicine physician"


def _classify_intent_rule_based(text: str, default_city: str) -> tuple[str, dict[str, Any]]:
    lower = text.strip().lower()
    extracted: dict[str, Any] = {"city": _extract_city(text, default_city)}

    # 1. Explicit Ambulance emergency (highest priority)
    if _matches(
        lower,
        [
            "ambulance", "108", "call an ambulance", "send ambulance", "need an ambulance",
            "एम्बुलेंस", "एंबुलेंस", "१०८", "108 पर कॉल",
        ],
    ):
        return "CALL_AMBULANCE", extracted

    # 2. General Help / Emergency distress (use exact distress phrases so "prevent falls" goes to wellness AI!)
    is_distress_fall = bool(
        re.search(r"\b(i fell|just fell|fell down|have fallen|had a fall|i am falling)\b", lower)
    )
    if is_distress_fall or _matches(
        lower,
        [
            "emergency", "i need help", "help me", "chest pain", "can't breathe",
            "cannot breathe", "breathing problem", "unwell urgently", "sos",
            "मुझे मदद चाहिए", "मदद चाहिए", "मदद करो", "आपात", "बचाओ", "गिर गया", "गिर गई",
            "सीने में दर्द", "सांस नहीं", "दर्द हो रहा", "सहायता चाहिए",
        ],
    ):
        return "REQUEST_HELP", extracted

    # 3. Hospital discovery (Olostep Emergency Assistance Agent)
    if _matches(
        lower,
        [
            "hospital", "nearby hospital", "find a hospital", "find hospital", "closest hospital",
            "show hospital", "अस्पताल", "नजदीकी अस्पताल", "पास का अस्पताल", "हॉस्पिटल",
        ],
    ):
        return "FIND_HOSPITAL", extracted

    # 4. Elderly care / physiotherapy / home care services (Olostep Care Coordination Agent)
    if _matches(
        lower,
        [
            "physiotherap", "home care", "home-care", "elderly care service", "old age",
            "senior citizen support", "nursing service", "care service",
            "फिजियोथेरेपी", "फिजियो", "होम केयर", "बुजुर्ग देखभाल सेवा", "देखभाल सेवा",
        ],
    ):
        if "physio" in lower or "फिजियो" in lower:
            extracted["service_type"] = "physiotherapy centre"
        elif "home" in lower or "होम" in lower:
            extracted["service_type"] = "home care elderly service"
        else:
            extracted["service_type"] = "elderly care service"
        return "FIND_CARE_SERVICE", extracted

    # 5. Govt guidelines / senior citizen helpline / schemes (Olostep Care Intelligence Agent)
    if _matches(
        lower,
        [
            "helpline", "elderline", "14567", "welfare scheme", "government scheme",
            "govt scheme", "senior citizen scheme", "guideline", "public health", "advisory",
            "सरकारी योजना", "हेल्पलाइन", "वरिष्ठ नागरिक हेल्पलाइन", "वरिष्ठ नागरिक योजना", "गाइडलाइन",
        ],
    ):
        extracted["topic"] = text.strip()
        return "CARE_GUIDELINES", extracted

    # 6. Call specific person / role (DB contacts ONLY)
    if _matches(
        lower,
        [
            "call my doctor", "call doctor", "call family doctor", "phone doctor",
            "call dr", "speak to doctor", "डॉक्टर को फोन", "डॉक्टर को कॉल", "डॉक्टर से बात",
        ],
    ):
        return "CALL_DOCTOR", extracted

    if _matches(
        lower,
        [
            "call my caregiver", "call caregiver", "contact caregiver", "call sunita",
            "phone sunita", "केयरगिवर को फोन", "देखभालकर्ता को फोन", "सुनीता को फोन", "सुनीता को कॉल",
        ],
    ):
        return "CALL_CAREGIVER", extracted

    if _matches(
        lower,
        [
            "call my daughter", "call daughter", "call family", "contact family",
            "call anjali", "phone anjali", "speak to anjali", "call my son",
            "बेटी को फोन", "बेटी को कॉल", "अंजलि को फोन", "अंजलि को कॉल", "बेटी से बात",
            "परिवार को फोन", "परिवार से बात", "घर पर फोन",
        ],
    ):
        return "CALL_FAMILY", extracted

    # 7. Doctor availability / booking (check conflict FIRST!)
    is_booking_verb = _matches(
        lower,
        [
            "book", "book appt", "schedule", "fix an appointment", "make an appointment", "reserve",
            "is doctor free", "is dr", "doctor free", "available", "slot", "free at",
            "बुक", "अपॉइंटमेंट तय", "अपॉइंटमेंट चाहिए", "अपॉइंटमेंट लेनी", "अपॉइंटमेंट लेना",
            "समय खाली", "डॉक्टर खाली", "उपलब्ध", "डॉक्टर फ्री",
        ],
    )
    mentions_doc_appt = _matches(
        lower,
        ["appointment", "doctor", "dr.", "dr ", "physician", "डॉक्टर", "अपॉइंटमेंट"],
    )
    if is_booking_verb and mentions_doc_appt:
        d_str, t_str = _extract_date_time(text)
        extracted["scheduled_date"] = d_str
        extracted["scheduled_time"] = t_str
        extracted["reason"] = "Appointment requested via Care Assistant"
        return "BOOK_APPOINTMENT", extracted

    # 8. Find specialist doctor online (Olostep Doctor Discovery Agent)
    if _matches(
        lower,
        [
            "find a doctor", "find doctor", "search doctor", "cardiologist", "orthopaedic",
            "eye doctor", "dentist", "clinic near", "specialist", "डॉक्टर खोजें", "अच्छा डॉक्टर",
            "हृदय रोग विशेषज्ञ", "हड्डी का डॉक्टर",
        ],
    ):
        extracted["specialty"] = _extract_specialty(text)
        return "FIND_DOCTOR", extracted

    # 9. Check existing appointment
    if _matches(
        lower,
        [
            "appointment", "when is my doctor", "doctor visit", "next visit with doctor",
            "अपॉइंटमेंट", "डॉक्टर की अपॉइंटमेंट", "डॉक्टर कब",
        ],
    ):
        return "CHECK_APPOINTMENT", extracted

    # 10. Medicine reminder
    if _matches(
        lower,
        [
            "medicine", "medication", "tablet", "pill", "pharmacy", "refill",
            "दवाई", "दवा", "गोली", "मेडिसिन",
        ],
    ):
        return "MEDICINE_REMINDER", extracted

    # 10b. Platform how-to & CareCircle help (BEFORE TASK_STATUS so "How do I request a neighbour visit?" matches here!)
    if _matches(
        lower,
        [
            "how do i request", "how to request", "request a neighbour", "request a neighbor",
            "how does carecircle", "how does the care circle", "how does this app",
            "how does otp", "how to verify", "what is carecircle", "what can you do",
            "पड़ोसी की मुलाकात कैसे", "ऐप कैसे काम", "ओटीपी कैसे काम", "कैसे अनुरोध करें",
        ],
    ):
        extracted["help_topic"] = lower
        return "PLATFORM_HELP", extracted

    # 11. OTP / verification inbox
    if _matches(
        lower,
        [
            "otp", "code", "verify", "verification", "sms", "inbox", "confirm visit",
            "ओटीपी", "कोड", "सत्यापन", "मैसेज", "पुष्टि",
        ],
    ):
        return "OTP_VERIFICATION", extracted

    # 12. Specific task/helper status ("Has Amit completed today's visit?")
    if (
        _matches(lower, ["has amit", "has sunita", "amit", "sunita", "neighbour", "neighbor", "completed the visit", "completed today", "visit status", "अमित", "सुनीता", "पड़ोसी"])
        and _matches(lower, ["complete", "done", "finish", "status", "visit", "today", "पूरा", "किया", "आई", "आए", "स्थिति", "खत्म"])
    ):
        if "amit" in lower or "अमित" in lower or "neighbour" in lower or "neighbor" in lower or "पड़ोसी" in lower:
            extracted["person_query"] = "amit"
        elif "sunita" in lower or "सुनीता" in lower:
            extracted["person_query"] = "sunita"
        return "TASK_STATUS", extracted

    # 13. Check-in (status OR request to check in)
    if _matches(
        lower,
        [
            "check in", "check-in", "checkin", "i am okay", "i am fine", "i am doing well",
            "चेक इन", "चेक-इन", "चेकइन", "मैं ठीक हूँ", "हाजिरी",
        ],
    ):
        wants_perform = _matches(
            lower,
            [
                "want to check in", "do my check", "check me in", "mark check", "perform check",
                "कर दो", "करना है", "करें", "मैं ठीक हूँ", "i am okay", "i am fine", "i am doing well",
            ],
        )
        extracted["perform_checkin"] = wants_perform
        return "CHECK_IN", extracted

    # 14. Daily tasks
    if _matches(
        lower,
        [
            "task", "what do i have", "today's schedule", "to do", "todo", "today",
            "activities", "schedule", "आज क्या", "आज मुझे क्या", "कार्य", "काम", "शेड्यूल",
        ],
    ):
        return "CHECK_DAILY_TASKS", extracted

    return "GENERAL_CONVERSATION", extracted


def _try_llm_classify(text: str, language: str) -> tuple[str | None, str | None]:
    """Optional OpenAI intent classifier + calm conversational answer when configured."""
    if not settings.OPENAI_API_KEY:
        return None, None
    try:
        intents_list = ", ".join(sorted(SUPPORTED_INTENTS))
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.OPENAI_MODEL,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are Care Assistant for an elderly-care app in India. "
                                f"Classify the user's message into EXACTLY ONE intent from: [{intents_list}]. "
                                "Never invent phone numbers, diagnoses, prescriptions, or task statuses. "
                                "Reply JSON: {\"intent\": \"...\", \"reply\": \"short warm reply in "
                                f"{'simple everyday Hindi' if language == 'hi' else 'simple clear English'} if GENERAL_CONVERSATION else empty string\"}}."
                            ),
                        },
                        {"role": "user", "content": text},
                    ],
                    "max_tokens": 120,
                    "temperature": 0.1,
                },
            )
            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                intent = str(parsed.get("intent") or "").upper()
                if intent in SUPPORTED_INTENTS:
                    return intent, str(parsed.get("reply") or "").strip() or None
    except Exception:
        return None, None
    return None, None


def _build_assistant_nodes(db: Session, user: User):
    elderly = get_primary_elderly(db)
    elderly_id = elderly.id if elderly else user.id
    profile = db.query(ElderlyProfile).filter(ElderlyProfile.user_id == elderly_id).first()
    elderly_name = profile.display_name if profile else (elderly.full_name if elderly else user.full_name)
    default_city = (profile.city if profile and profile.city else settings.DEFAULT_CITY) or "Nagpur"

    def recognize_intent_node(state: AssistantState) -> dict[str, Any]:
        transcript = state["transcript"].strip()
        lang = "hi" if (state.get("language") == "hi" or _contains_devanagari(transcript)) else "en"
        pending_intent = state.get("pending_intent")
        pending_payload = state.get("pending_payload") or {}
        mode = "langgraph_rule_based"

        # If user pressed a confirmation button with explicit pending_intent, honor it safely!
        if state.get("confirmed") and pending_intent in SUPPORTED_INTENTS:
            return {
                "language": lang,
                "intent": pending_intent,
                "extracted": {**pending_payload, "city": state.get("location") or pending_payload.get("city") or default_city},
                "execution_mode": mode,
            }

        rule_intent, extracted = _classify_intent_rule_based(transcript, default_city)
        if state.get("location"):
            extracted["city"] = state["location"]

        chosen_intent = rule_intent
        if settings.OPENAI_API_KEY and rule_intent == "GENERAL_CONVERSATION":
            llm_intent, llm_reply = _try_llm_classify(transcript, lang)
            if llm_intent:
                chosen_intent = llm_intent
                mode = "langgraph_llm_assisted"
                if llm_reply:
                    extracted["llm_reply"] = llm_reply

        return {
            "language": lang,
            "intent": chosen_intent,
            "extracted": extracted,
            "execution_mode": mode,
        }

    def check_permissions_node(state: AssistantState) -> dict[str, Any]:
        intent = state["intent"]
        lang = state["language"]

        # Hard RBAC boundaries: neighbours cannot access private contacts, medical info, check-ins, or appointments
        neighbour_blocked = {
            "CALL_FAMILY",
            "CALL_DOCTOR",
            "CHECK_IN",
            "CHECK_APPOINTMENT",
            "BOOK_APPOINTMENT",
            "MEDICINE_REMINDER",
            "OTP_VERIFICATION",
        }
        if user.role == "neighbour" and intent in neighbour_blocked:
            msg_hi = "माफ़ कीजिए, गोपनीयता नियमों के कारण आप यह निजी जानकारी नहीं देख सकते।"
            msg_en = "Sorry, privacy permissions do not allow neighbours to access private resident contacts, check-ins, medical appointments, or OTP codes."
            return {
                "permitted": False,
                "permission_error": msg_hi if lang == "hi" else msg_en,
            }

        if user.role == "caregiver" and intent in {"OTP_VERIFICATION", "BOOK_APPOINTMENT"}:
            msg_hi = "केवल वरिष्ठ सदस्य या परिवार ही यह कार्य कर सकते हैं।"
            msg_en = "Only the elderly resident or authorised family member can perform this action."
            return {
                "permitted": False,
                "permission_error": msg_hi if lang == "hi" else msg_en,
            }

        return {"permitted": True, "permission_error": ""}

    def execute_action_node(state: AssistantState) -> dict[str, Any]:
        lang = state["language"]
        intent = state["intent"]
        confirmed = bool(state.get("confirmed"))
        ext = state.get("extracted") or {}

        if not state.get("permitted"):
            return {
                "agent_used": "Privacy and Consent Agent",
                "requires_confirmation": False,
                "action": "none",
                "response_type": "permission_denied",
                "spoken_text": state["permission_error"],
                "data": {"permission_denied": True},
                "activity_status": "denied",
            }

        # ------------------------------------------------------------------
        # 1. CALL_AMBULANCE (Emergency Assistance — never delayed, independent of Olostep!)
        # ------------------------------------------------------------------
        if intent == "CALL_AMBULANCE":
            if confirmed:
                ev = EmergencyEvent(
                    elderly_id=elderly_id,
                    triggered_by_id=user.id,
                    action_type="ambulance_108",
                    target_name="Ambulance 108",
                    target_phone="108",
                    confirmed=True,
                    notes="Confirmed via Care Assistant. Device calling interface (tel:108) requested — call completion not automatically confirmed.",
                )
                db.add(ev)
                db.flush()
                al = Alert(
                    elderly_id=elderly_id,
                    level="emergency",
                    category="emergency_request",
                    title="Emergency Assistance Triggered: Ambulance 108",
                    title_hi="आपातकालीन सहायता अनुरोध: एम्बुलेंस 108",
                    message=f"{user.full_name} confirmed Ambulance 108 via Care Assistant. Calling interface opened (call connection not confirmed by app). Contact immediately!",
                    message_hi=f"{user.full_name} ने केयर असिस्टेंट से एम्बुलेंस 108 की पुष्टि की। कॉल स्क्रीन खोली गई है (कॉल पूरी हुई या नहीं, ऐप इसकी पुष्टि नहीं कर सकता)। कृपया तुरंत संपर्क करें!",
                    reason="User-confirmed ambulance emergency request via Care Assistant.",
                    related_entity_type="emergency_event",
                    related_entity_id=ev.id,
                )
                db.add(al)
                db.flush()
                for fam in db.query(User).filter(User.role == "family").all():
                    create_notification(
                        db,
                        user_id=fam.id,
                        title="EMERGENCY: Ambulance 108 Requested",
                        title_hi="आपातकालीन सूचना: एम्बुलेंस 108 अनुरोध",
                        message=f"{user.full_name} requested to call 108 via Care Assistant. Dialer initiated — please call right away!",
                        message_hi=f"{user.full_name} ने 108 पर कॉल करने का अनुरोध किया है। कृपया तुरंत संपर्क करें!",
                        category="emergency",
                        level="emergency",
                        related_entity_type="alert",
                        related_entity_id=al.id,
                    )
                log_audit(
                    db,
                    actor=user,
                    action="EMERGENCY_ACTION_LOGGED",
                    resource_type="emergency_event",
                    resource_id=ev.id,
                    details="Care Assistant confirmed ambulance_108 (tel:108 dialer prepared; connection unconfirmed).",
                )
                fam_name = profile.primary_contact_name if profile and profile.primary_contact_name else ""
                fam_phone = profile.primary_contact_phone if profile and profile.primary_contact_phone else ""
                spoken = (
                    "मैं 108 के लिए कॉल स्क्रीन खोल रहा हूँ। ध्यान दें: यह ऐप यह पुष्टि नहीं कर सकता कि कॉल लग गई है या पूरी हुई है। आपके परिवार को सूचना भेज दी गई है।"
                    if lang == "hi"
                    else "Opening your phone's calling screen for Ambulance 108. Please note: opening the dialer does not confirm that the ambulance has been contacted. Your emergency request has been recorded and authorised family notified where connectivity is available."
                )
                return {
                    "agent_used": "Emergency Assistance Agent",
                    "requires_confirmation": False,
                    "action": "initiate_call",
                    "response_type": "emergency_call_initiated",
                    "spoken_text": spoken,
                    "data": {
                        "name": "Ambulance 108",
                        "phone": "108",
                        "call_status": "dialer_requested_not_completed",
                        "emergency_event_id": ev.id,
                        "family_contact_name": fam_name,
                        "family_contact_phone": fam_phone,
                    },
                    "activity_status": "completed",
                }

            spoken = (
                "मैं एम्बुलेंस बुलाने में आपकी मदद कर सकता हूँ। क्या आप चाहते हैं कि मैं 108 पर कॉल करूँ?"
                if lang == "hi"
                else "I can help you call an ambulance. Do you want me to call 108?"
            )
            return {
                "agent_used": "Emergency Assistance Agent",
                "requires_confirmation": True,
                "pending_action": "initiate_call",
                "action": "await_confirmation",
                "response_type": "confirm_emergency",
                "spoken_text": spoken,
                "confirm_label": "हाँ, 108 पर कॉल करें" if lang == "hi" else "YES, CALL 108",
                "cancel_label": "रद्द करें" if lang == "hi" else "CANCEL",
                "data": {"name": "Ambulance 108", "phone": "108", "pending_intent": "CALL_AMBULANCE"},
                "activity_status": "awaiting_confirmation",
            }

        # ------------------------------------------------------------------
        # 2. REQUEST_HELP (Emergency help prompt)
        # ------------------------------------------------------------------
        if intent == "REQUEST_HELP":
            if confirmed:
                return {
                    "agent_used": "Emergency Assistance Agent",
                    "requires_confirmation": False,
                    "action": "open_emergency_modal",
                    "response_type": "emergency_help",
                    "spoken_text": (
                        "आपातकालीन सहायता स्क्रीन खोल रहा हूँ। आप तुरंत एम्बुलेंस 108 या अपने परिवार को कॉल कर सकते हैं।"
                        if lang == "hi"
                        else "Opening Emergency Help right now. You can immediately choose Ambulance 108, your family, or your doctor."
                    ),
                    "data": {
                        "ambulance": "108",
                        "family_contact_name": profile.primary_contact_name if profile else "",
                        "family_contact_phone": profile.primary_contact_phone if profile else "",
                    },
                    "activity_status": "completed",
                }
            return {
                "agent_used": "Emergency Assistance Agent",
                "requires_confirmation": True,
                "pending_action": "open_emergency_modal",
                "action": "await_confirmation",
                "response_type": "confirm_emergency",
                "spoken_text": (
                    "क्या आपको तुरंत मदद चाहिए? मैं आपातकालीन सहायता (108 और परिवार) खोल सकता हूँ।"
                    if lang == "hi"
                    else "Do you need immediate help? I can open Emergency Help with Ambulance 108 and your family contacts right away."
                ),
                "confirm_label": "हाँ, सहायता खोलें" if lang == "hi" else "YES, OPEN EMERGENCY HELP",
                "cancel_label": "रद्द करें" if lang == "hi" else "CANCEL",
                "data": {"ambulance": "108", "pending_intent": "REQUEST_HELP"},
                "activity_status": "awaiting_confirmation",
            }

        # ------------------------------------------------------------------
        # 3. CALL_FAMILY / CALL_DOCTOR / CALL_CAREGIVER (DB contacts ONLY — zero fabricated numbers!)
        # ------------------------------------------------------------------
        if intent in ("CALL_FAMILY", "CALL_DOCTOR", "CALL_CAREGIVER"):
            contact_name = ""
            contact_phone = ""
            role_label_en = "contact"
            role_label_hi = "संपर्क"
            ev_type = "call_family"

            if intent == "CALL_FAMILY":
                role_label_en = "daughter / primary family contact"
                role_label_hi = "बेटी / मुख्य परिवार सदस्य"
                ev_type = "call_family"
                if profile and profile.primary_contact_phone:
                    contact_name = profile.primary_contact_name or "Family Member"
                    contact_phone = profile.primary_contact_phone
                else:
                    fam_user = db.query(User).filter(User.role == "family", User.is_active.is_(True)).first()
                    if fam_user and fam_user.phone:
                        contact_name = fam_user.full_name
                        contact_phone = fam_user.phone
            elif intent == "CALL_DOCTOR":
                role_label_en = "family doctor"
                role_label_hi = "पारिवारिक डॉक्टर"
                ev_type = "call_doctor"
                doc = (
                    db.query(User).filter(User.id == profile.family_doctor_id).first()
                    if profile and profile.family_doctor_id
                    else db.query(User).filter(User.role == "doctor", User.is_active.is_(True)).first()
                )
                if doc and doc.phone:
                    contact_name = doc.full_name
                    contact_phone = doc.phone
            else:
                role_label_en = "caregiver"
                role_label_hi = "देखभालकर्ता"
                ev_type = "call_caregiver"
                cg = db.query(User).filter(User.role == "caregiver", User.is_active.is_(True)).first()
                if cg and cg.phone:
                    contact_name = cg.full_name
                    contact_phone = cg.phone

            if not contact_phone:
                spoken = (
                    f"अभी {role_label_hi} का फोन नंबर सेव नहीं है। कृपया परिवार से सेटिंग्स में नंबर जोड़ने के लिए कहें।"
                    if lang == "hi"
                    else f"No phone number is currently configured for your {role_label_en}. Please ask your family to add it in Emergency Contacts."
                )
                return {
                    "agent_used": "Care Coordination Agent",
                    "requires_confirmation": False,
                    "action": "none",
                    "response_type": "missing_contact",
                    "spoken_text": spoken,
                    "data": {"missing_contact": True},
                    "activity_status": "fallback",
                }

            if confirmed:
                ev = EmergencyEvent(
                    elderly_id=elderly_id,
                    triggered_by_id=user.id,
                    action_type=ev_type,
                    target_name=contact_name,
                    target_phone=contact_phone,
                    confirmed=True,
                    notes=f"Confirmed via Care Assistant. Dialer requested for {contact_name} (call completion not confirmed by app).",
                )
                db.add(ev)
                db.flush()
                spoken = (
                    f"{contact_name} को कॉल करने के लिए फोन स्क्रीन खोल रहा हूँ। यह ऐप यह नहीं बता सकता कि कॉल लग गई है या नहीं।"
                    if lang == "hi"
                    else f"Opening the calling screen for {contact_name} ({contact_phone}). Note: opening the dialer initiates a call request and does not confirm the call was answered."
                )
                return {
                    "agent_used": "Emergency Assistance Agent",
                    "requires_confirmation": False,
                    "action": "initiate_call",
                    "response_type": "call_initiated",
                    "spoken_text": spoken,
                    "data": {
                        "name": contact_name,
                        "phone": contact_phone,
                        "call_status": "dialer_requested_not_completed",
                    },
                    "activity_status": "completed",
                }

            spoken = (
                f"क्या आप {contact_name} ({contact_phone}) को फोन करना चाहते हैं?"
                if lang == "hi"
                else f"Would you like me to call {contact_name} ({contact_phone})?"
            )
            return {
                "agent_used": "Emergency Assistance Agent",
                "requires_confirmation": True,
                "pending_action": "initiate_call",
                "action": "await_confirmation",
                "response_type": "confirm_call",
                "spoken_text": spoken,
                "confirm_label": f"हाँ, कॉल करें" if lang == "hi" else f"YES, CALL {contact_name.upper()}",
                "cancel_label": "रद्द करें" if lang == "hi" else "CANCEL",
                "data": {"name": contact_name, "phone": contact_phone, "pending_intent": intent},
                "activity_status": "awaiting_confirmation",
            }

        # ------------------------------------------------------------------
        # 4. FIND_HOSPITAL (Olostep -> Emergency Assistance Agent)
        # ------------------------------------------------------------------
        if intent == "FIND_HOSPITAL":
            city = ext.get("city") or default_city
            hosp_res = discover_hospitals(
                db, user=user, elderly_id=elderly_id, city=city
            )
            hospitals = hosp_res.get("hospitals", [])
            if hospitals:
                top_names = ", ".join(h["name"] for h in hospitals[:3])
                if hosp_res.get("source_mode") == "verified_directory_fallback":
                    spoken = (
                        f"अभी लाइव ऑनलाइन खोज उपलब्ध नहीं है, इसलिए मैं {city} के सत्यापित अस्पताल दिखा रहा हूँ: {top_names}। आपातकाल में तुरंत 108 पर कॉल करें।"
                        if lang == "hi"
                        else f"Live web search is unavailable right now, so I am showing verified public hospitals in {city}: {top_names}. Remember, dial 108 for an ambulance."
                    )
                else:
                    spoken = (
                        f"मैंने {city} में {len(hospitals)} अस्पताल की आधिकारिक जानकारी खोजी है: {top_names}। स्रोत लिंक नीचे दिखाए गए हैं। बेड या एम्बुलेंस की उपलब्धता की पुष्टि के लिए अस्पताल या 108 से संपर्क करें।"
                        if lang == "hi"
                        else f"I found {len(hospitals)} hospital listings in {city}: {top_names}. Official source links are shown below. This does not confirm live bed or ambulance availability — dial 108 in an emergency."
                    )
            else:
                spoken = (
                    f"अभी {city} के अस्पतालों की लाइव जानकारी उपलब्ध नहीं हो सकी। आपातकाल में कृपया 108 पर कॉल करें।"
                    if lang == "hi"
                    else f"I could not retrieve hospital listings for {city} right now. In an emergency, please dial 108 immediately."
                )
            return {
                "agent_used": "Emergency Assistance Agent",
                "requires_confirmation": False,
                "action": "show_hospitals",
                "response_type": "hospitals",
                "spoken_text": spoken,
                "sources": hosp_res.get("sources", []),
                "retrieved_at": hosp_res.get("retrieved_at"),
                "source_mode": hosp_res.get("source_mode"),
                "disclaimer": hosp_res.get("disclaimer"),
                "data": {"city": city, "hospitals": hospitals, "ambulance_number": "108", "note": hosp_res.get("note", "")},
                "activity_status": "completed" if hospitals else "fallback",
            }

        # ------------------------------------------------------------------
        # 5. FIND_DOCTOR (Olostep -> Doctor Discovery Agent)
        # ------------------------------------------------------------------
        if intent == "FIND_DOCTOR":
            city = ext.get("city") or default_city
            spec = ext.get("specialty") or "geriatric medicine physician"
            res = discover_doctors(db, user=user, elderly_id=elderly_id, specialty=spec, city=city)
            docs = res.get("doctors", [])
            if docs:
                spoken = (
                    f"{city} में {spec} के लिए {len(docs)} सार्वजनिक क्लिनिक परिणाम मिले हैं। बुकिंग से पहले क्लिनिक से समय की पुष्टि करें।"
                    if lang == "hi"
                    else f"I found {len(docs)} public listings for {spec} in {city}. Appointment availability is not confirmed from websites — please check with the clinic or book your registered family doctor."
                )
            else:
                spoken = (
                    f"अभी {city} में डॉक्टर की ऑनलाइन खोज उपलब्ध नहीं है। आप अपने पारिवारिक डॉक्टर के उपलब्ध समय देख सकते हैं।"
                    if lang == "hi"
                    else f"Live doctor web discovery is temporarily unavailable for {city}. You can still view and book your registered family doctor in Appointments."
                )
            return {
                "agent_used": "Doctor Discovery Agent",
                "requires_confirmation": False,
                "action": "show_research",
                "response_type": "doctor_discovery",
                "spoken_text": spoken,
                "sources": res.get("sources", []),
                "retrieved_at": res.get("retrieved_at"),
                "source_mode": res.get("source_mode"),
                "disclaimer": res.get("disclaimer"),
                "data": {"city": city, "specialty": spec, "doctors": docs},
                "activity_status": "completed" if docs else "fallback",
            }

        # ------------------------------------------------------------------
        # 6. FIND_CARE_SERVICE (Olostep -> Care Coordination Agent)
        # ------------------------------------------------------------------
        if intent == "FIND_CARE_SERVICE":
            city = ext.get("city") or default_city
            svc = ext.get("service_type") or "elderly care service"
            res = discover_care_services(db, user=user, elderly_id=elderly_id, service_type=svc, city=city)
            items = res.get("services", [])
            if items:
                spoken = (
                    f"{city} में {svc} के लिए {len(items)} सार्वजनिक जानकारी परिणाम मिले हैं। स्रोत लिंक नीचे हैं।"
                    if lang == "hi"
                    else f"I found {len(items)} public listings for {svc} in {city}. Official links are displayed below."
                )
            else:
                spoken = (
                    f"अभी {city} में {svc} के लिए ऑनलाइन खोज उपलब्ध नहीं है। परिवार के सदस्य इसे बाद में दोबारा खोज सकते हैं।"
                    if lang == "hi"
                    else f"Live web discovery for {svc} in {city} is currently unavailable. Please try again later or ask your family member."
                )
            return {
                "agent_used": "Care Coordination Agent",
                "requires_confirmation": False,
                "action": "show_research",
                "response_type": "care_services",
                "spoken_text": spoken,
                "sources": res.get("sources", []),
                "retrieved_at": res.get("retrieved_at"),
                "source_mode": res.get("source_mode"),
                "disclaimer": res.get("disclaimer"),
                "data": {"city": city, "service_type": svc, "services": items},
                "activity_status": "completed" if items else "fallback",
            }

        # ------------------------------------------------------------------
        # 7. CARE_GUIDELINES (Olostep -> Care Intelligence Agent)
        # ------------------------------------------------------------------
        if intent == "CARE_GUIDELINES":
            topic = ext.get("topic") or "India senior citizen helpline Elderline 14567"
            res = research_elderly_guidelines(db, user=user, elderly_id=elderly_id, topic=topic)
            if res.get("source_mode") == "official_reference_fallback":
                spoken = (
                    "लाइव ऑनलाइन खोज अभी उपलब्ध नहीं है। भारत सरकार की आधिकारिक वरिष्ठ नागरिक हेल्पलाइन (Elderline) 14567 है। नीचे आधिकारिक लिंक दिए गए हैं।"
                    if lang == "hi"
                    else "Live web lookup is currently unavailable. Here are verified official Government of India resources, including Elderline 14567, shown below."
                )
            else:
                spoken = (
                    "मुझे आधिकारिक जानकारी मिली है। यह सामान्य जानकारी है, डॉक्टर की सलाह का विकल्प नहीं।"
                    if lang == "hi"
                    else "I retrieved public guidance with official source links below. This is general information only, not medical advice."
                )
            return {
                "agent_used": "Care Intelligence Agent",
                "requires_confirmation": False,
                "action": "show_research",
                "response_type": "guidelines",
                "spoken_text": spoken,
                "sources": res.get("sources", []),
                "retrieved_at": res.get("retrieved_at"),
                "source_mode": res.get("source_mode"),
                "disclaimer": res.get("disclaimer"),
                "data": {"topic": topic, "answer": res.get("answer", "")},
                "activity_status": "completed" if res.get("sources") else "fallback",
            }

        # ------------------------------------------------------------------
        # 8. BOOK_APPOINTMENT — CHECKS WHETHER DOCTOR IS FREE FIRST!
        # ------------------------------------------------------------------
        if intent == "BOOK_APPOINTMENT":
            doc = (
                db.query(User).filter(User.id == profile.family_doctor_id).first()
                if profile and profile.family_doctor_id
                else db.query(User).filter(User.role == "doctor", User.is_active.is_(True)).first()
            )
            if not doc:
                spoken = (
                    "अभी कोई पारिवारिक डॉक्टर सिस्टम में दर्ज नहीं हैं।"
                    if lang == "hi"
                    else "No registered family doctor is currently configured."
                )
                return {
                    "agent_used": "Doctor Discovery Agent",
                    "requires_confirmation": False,
                    "action": "none",
                    "response_type": "text",
                    "spoken_text": spoken,
                    "data": {},
                    "activity_status": "fallback",
                }

            req_date = ext.get("scheduled_date") or (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
            req_time = normalize_time_str(ext.get("scheduled_time") or "")
            reason = ext.get("reason") or "Routine check-up requested via Care Assistant"

            # If user didn't give a time yet, show free & booked slots honestly!
            if not req_time:
                avail = get_doctor_day_availability(db, doc.id, req_date, viewer=user)
                free_list = avail["available_times"]
                spoken = (
                    f"{doc.full_name} के पास {req_date} को ये समय खाली हैं: {', '.join(free_list[:5]) or 'कोई नहीं'}। कृपया कोई एक समय चुनें।"
                    if lang == "hi"
                    else f"I checked {doc.full_name}'s calendar for {req_date}. Free slots: {', '.join(free_list[:5]) or 'none'}. Please tap a free time or say a time."
                )
                return {
                    "agent_used": "Care Coordination Agent",
                    "requires_confirmation": False,
                    "action": "show_appointment_slots",
                    "response_type": "appointment_availability",
                    "spoken_text": spoken,
                    "data": {
                        "doctor_id": doc.id,
                        "doctor_name": doc.full_name,
                        "date": req_date,
                        "slots": avail["slots"],
                        "available_times": free_list,
                    },
                    "activity_status": "completed",
                }

            # ALWAYS check whether doctor is free or has another appointment FIRST!
            conflict_check = check_doctor_slot_conflict(
                db, doc.id, req_date, req_time, viewer=user, language=lang
            )
            if not conflict_check["is_free"]:
                spoken = conflict_check["message"]
                return {
                    "agent_used": "Care Coordination Agent",
                    "requires_confirmation": False,
                    "action": "show_appointment_slots",
                    "response_type": "appointment_conflict",
                    "spoken_text": spoken,
                    "data": {
                        "doctor_id": doc.id,
                        "doctor_name": doc.full_name,
                        "date": conflict_check["next_available_date"],
                        "requested_date": req_date,
                        "requested_time": req_time,
                        "is_free": False,
                        "next_available_slots": conflict_check["next_available_slots"],
                    },
                    "activity_status": "completed",
                }

            if confirmed:
                ok, appt, err = book_appointment_checked(
                    db,
                    doctor_id=doc.id,
                    scheduled_date=req_date,
                    scheduled_time=req_time,
                    reason=reason,
                    actor=user,
                )
                if not ok:
                    return {
                        "agent_used": "Care Coordination Agent",
                        "requires_confirmation": False,
                        "action": "show_appointment_slots",
                        "response_type": "appointment_conflict",
                        "spoken_text": err.get("error_hi") if lang == "hi" else err.get("error"),
                        "data": {
                            "doctor_id": doc.id,
                            "doctor_name": doc.full_name,
                            "is_free": False,
                            "date": err.get("next_available_date", req_date),
                            "next_available_slots": err.get("next_available_slots", []),
                        },
                        "activity_status": "completed",
                    }
                emit_ws_safely({"type": "appointment_booked", "id": appt.id})
                spoken = (
                    f"जी, मैंने जांच कर ली थी कि डॉक्टर खाली हैं। आपकी अपॉइंटमेंट {doc.full_name} के साथ {req_date} को {appt.scheduled_time} बजे पक्की हो गई है।"
                    if lang == "hi"
                    else f"Confirmed! I checked that {doc.full_name} was free, and your appointment is now booked for {req_date} at {appt.scheduled_time}. Your family and doctor have been notified."
                )
                return {
                    "agent_used": "Care Coordination Agent",
                    "requires_confirmation": False,
                    "action": "navigate_appointments",
                    "response_type": "appointment_booked",
                    "spoken_text": spoken,
                    "data": {
                        "appointment_id": appt.id,
                        "doctor_id": doc.id,
                        "doctor_name": doc.full_name,
                        "scheduled_date": req_date,
                        "scheduled_time": appt.scheduled_time,
                    },
                    "activity_status": "completed",
                }

            # Slot is free — ask confirmation before booking!
            spoken = (
                f"मैंने डॉक्टर का शेड्यूल जांच लिया है — {doc.full_name} {req_date} को {req_time} बजे खाली हैं। क्या मैं यह अपॉइंटमेंट पक्की कर दूँ?"
                if lang == "hi"
                else f"I checked {doc.full_name}'s schedule — they are free on {req_date} at {req_time}. Would you like me to confirm this appointment?"
            )
            return {
                "agent_used": "Care Coordination Agent",
                "requires_confirmation": True,
                "pending_action": "book_appointment",
                "action": "await_confirmation",
                "response_type": "confirm_booking",
                "spoken_text": spoken,
                "confirm_label": "हाँ, अपॉइंटमेंट बुक करें" if lang == "hi" else "YES, BOOK APPOINTMENT",
                "cancel_label": "रद्द करें" if lang == "hi" else "CANCEL",
                "data": {
                    "pending_intent": "BOOK_APPOINTMENT",
                    "doctor_id": doc.id,
                    "doctor_name": doc.full_name,
                    "scheduled_date": req_date,
                    "scheduled_time": req_time,
                    "reason": reason,
                    "is_free": True,
                },
                "activity_status": "awaiting_confirmation",
            }

        # ------------------------------------------------------------------
        # 9. CHECK_APPOINTMENT
        # ------------------------------------------------------------------
        if intent == "CHECK_APPOINTMENT":
            appt = (
                db.query(Appointment)
                .filter(
                    Appointment.elderly_id == elderly_id,
                    Appointment.status.in_(["Confirmed", "Requested", "Rescheduled"]),
                )
                .order_by(Appointment.scheduled_date.asc(), Appointment.scheduled_time.asc())
                .first()
            )
            doc = db.query(User).filter(User.id == appt.doctor_id).first() if appt else db.query(User).filter(User.role == "doctor").first()
            doc_name = doc.full_name if doc else "your doctor"
            if appt:
                spoken = (
                    f"आपकी अगली अपॉइंटमेंट {doc_name} के साथ {appt.scheduled_date} को {appt.scheduled_time} बजे तय है ({appt.reason})।"
                    if lang == "hi"
                    else f"Your next {appt.status.lower()} appointment is with {doc_name} on {appt.scheduled_date} at {appt.scheduled_time} for {appt.reason}."
                )
            else:
                spoken = (
                    f"अभी {doc_name} के साथ कोई आगामी अपॉइंटमेंट बुक नहीं है। आप कभी भी डॉक्टर का खाली समय जांच कर बुक कर सकते हैं।"
                    if lang == "hi"
                    else f"You do not have an upcoming appointment with {doc_name}. Would you like to check available times and book one?"
                )
            return {
                "agent_used": "Care Coordination Agent",
                "requires_confirmation": False,
                "action": "show_appointment",
                "response_type": "appointment",
                "spoken_text": spoken,
                "data": {
                    "doctor_name": doc_name,
                    "has_appointment": appt is not None,
                    "appointment": (
                        {
                            "id": appt.id,
                            "scheduled_date": appt.scheduled_date,
                            "scheduled_time": appt.scheduled_time,
                            "reason": appt.reason,
                            "status": appt.status,
                        }
                        if appt
                        else None
                    ),
                },
                "activity_status": "completed",
            }

        # ------------------------------------------------------------------
        # 10. TASK_STATUS (Never treats Awaiting Verification as Verified Completed!)
        # ------------------------------------------------------------------
        if intent == "TASK_STATUS":
            person_q = (ext.get("person_query") or "").lower()
            all_tasks = (
                db.query(Task)
                .filter(Task.elderly_id == elderly_id, Task.status != "Cancelled")
                .order_by(Task.scheduled_at.desc())
                .all()
            )
            matched = []
            for t in all_tasks:
                assignee_name = (t.assigned_to.full_name if t.assigned_to else "").lower()
                if person_q and person_q in assignee_name:
                    matched.append(t)
                elif not person_q:
                    matched.append(t)

            if not matched:
                spoken = (
                    "मुझे इस नाम का कोई सक्रिय कार्य नहीं मिला।"
                    if lang == "hi"
                    else "I could not find a matching visit or task in today's records."
                )
                return {
                    "agent_used": "Task Verification Agent",
                    "requires_confirmation": False,
                    "action": "none",
                    "response_type": "tasks",
                    "spoken_text": spoken,
                    "data": {"tasks": []},
                    "activity_status": "completed",
                }

            # Prioritize active/awaiting verification task over older verified ones
            t = next(
                (x for x in matched if x.status != "Verified Completed"),
                matched[0],
            )
            assignee = t.assigned_to.full_name if t.assigned_to else "Helper"
            title_local = (t.title_hi or t.title) if lang == "hi" else t.title
            if t.status == "Awaiting Verification":
                spoken = (
                    f"{assignee} ने '{title_local}' पूरा करने की पुष्टि मांगी है, लेकिन यह अभी पूरा सत्यापित नहीं हुआ है। कृपया अपना 6 अंकों का ओटीपी डालकर पुष्टि करें।"
                    if lang == "hi"
                    else f"{assignee} has requested completion verification for '{t.title}', so its status is Awaiting Verification — it is NOT verified completed yet. Please enter your 6-digit OTP to confirm."
                )
            elif t.status == "Verified Completed":
                spoken = (
                    f"जी हाँ, '{title_local}' ({assignee}) {STATUS_LABELS_HI['Verified Completed']}।"
                    if lang == "hi"
                    else f"Yes, '{t.title}' by {assignee} is Verified Completed (confirmed with verification)."
                )
            elif t.status == "Overdue":
                spoken = (
                    f"'{title_local}' ({assignee}) अभी पूरा नहीं हुआ है और इसका समय निकल चुका है (Overdue)।"
                    if lang == "hi"
                    else f"No, '{t.title}' assigned to {assignee} is currently Overdue and has not been verified completed."
                )
            else:
                spoken = (
                    f"'{title_local}' ({assignee}) की वर्तमान स्थिति है: {STATUS_LABELS_HI.get(t.status, t.status)}।"
                    if lang == "hi"
                    else f"'{t.title}' assigned to {assignee} is currently {t.status} (not yet verified completed)."
                )

            return {
                "agent_used": "Task Verification Agent",
                "requires_confirmation": False,
                "action": "scroll_tasks",
                "response_type": "tasks",
                "spoken_text": spoken,
                "data": {
                    "tasks": [
                        {
                            "id": x.id,
                            "title": x.title,
                            "title_hi": x.title_hi or x.title,
                            "status": x.status,
                            "assigned_to_name": x.assigned_to.full_name if x.assigned_to else "",
                            "scheduled_at": x.scheduled_at.isoformat(),
                        }
                        for x in matched[:4]
                    ]
                },
                "activity_status": "completed",
            }

        # ------------------------------------------------------------------
        # 11. CHECK_IN (Status check OR self check-in execution!)
        # ------------------------------------------------------------------
        if intent == "CHECK_IN":
            wants_perform = bool(ext.get("perform_checkin"))
            target_ci = (
                db.query(CheckIn)
                .filter(CheckIn.elderly_id == elderly_id, CheckIn.status.in_(["missed", "pending"]))
                .order_by(CheckIn.scheduled_at.asc())
                .first()
            )
            if wants_perform and user.role == "elderly":
                if confirmed:
                    if not target_ci:
                        target_ci = CheckIn(
                            elderly_id=user.id,
                            label="Care Assistant Check-in",
                            label_hi="केयर असिस्टेंट चेक-इन",
                            period="wellness",
                            scheduled_at=datetime.now(timezone.utc),
                            status="pending",
                        )
                        db.add(target_ci)
                        db.flush()
                    now = datetime.now(timezone.utc)
                    target_ci.status = "completed"
                    target_ci.completed_at = now
                    target_ci.mood = "good"
                    target_ci.response_note = "Completed via Care Assistant voice/text command."
                    for al in (
                        db.query(Alert)
                        .filter(
                            Alert.related_entity_type == "check_in",
                            Alert.related_entity_id == target_ci.id,
                            Alert.status != "resolved",
                        )
                        .all()
                    ):
                        al.status = "resolved"
                        al.resolved_at = now
                        al.resolution_note = "Resolved — elderly checked in via Care Assistant."
                    for fam in db.query(User).filter(User.role == "family").all():
                        create_notification(
                            db,
                            user_id=fam.id,
                            title="Check-in completed via Care Assistant",
                            title_hi="केयर असिस्टेंट से चेक-इन पूरा हुआ",
                            message=f"{user.full_name} completed '{target_ci.label}' using Care Assistant.",
                            message_hi=f"{user.full_name} ने केयर असिस्टेंट से '{target_ci.label_hi or target_ci.label}' पूरा किया।",
                            category="checkin",
                            level="information",
                            related_entity_type="check_in",
                            related_entity_id=target_ci.id,
                        )
                    log_audit(db, actor=user, action="CHECKIN_COMPLETED", resource_type="check_in", resource_id=target_ci.id, details="Completed via Care Assistant.")
                    emit_ws_safely({"type": "checkin_updated", "id": target_ci.id, "status": "completed"})
                    spoken = (
                        "आपका चेक-इन पूरा हो गया है! धन्यवाद। मैंने परिवार को बता दिया है कि आप ठीक हैं।"
                        if lang == "hi"
                        else "Your check-in is complete! Thank you. I have let your family know you are doing well."
                    )
                    return {
                        "agent_used": "Check-in Monitor Agent",
                        "requires_confirmation": False,
                        "action": "refresh_data",
                        "response_type": "checkin_completed",
                        "spoken_text": spoken,
                        "data": {"checkin_id": target_ci.id, "status": "completed"},
                        "activity_status": "completed",
                    }
                spoken = (
                    "क्या मैं आपका अभी का चेक-इन 'मैं ठीक हूँ' के रूप में पूरा कर दूँ?"
                    if lang == "hi"
                    else "Would you like me to complete your check-in now and let your family know you are doing well?"
                )
                return {
                    "agent_used": "Check-in Monitor Agent",
                    "requires_confirmation": True,
                    "pending_action": "complete_checkin",
                    "action": "await_confirmation",
                    "response_type": "confirm_checkin",
                    "spoken_text": spoken,
                    "confirm_label": "हाँ, चेक-इन करें" if lang == "hi" else "YES, CHECK IN NOW",
                    "cancel_label": "रद्द करें" if lang == "hi" else "CANCEL",
                    "data": {"pending_intent": "CHECK_IN", "perform_checkin": True},
                    "activity_status": "awaiting_confirmation",
                }

            checkins = (
                db.query(CheckIn)
                .filter(CheckIn.elderly_id == elderly_id)
                .order_by(CheckIn.scheduled_at.asc())
                .all()
            )
            morning = next((c for c in checkins if c.period == "morning"), checkins[0] if checkins else None)
            if morning and morning.status == "completed":
                spoken = (
                    f"जी हाँ, {elderly_name}। आपका सुबह का चेक-इन पूरा हो गया है। आज सब ठीक है।"
                    if lang == "hi"
                    else f"Yes, {elderly_name}. Your morning check-in is completed. Everything is going well today."
                )
            elif morning and morning.status == "missed":
                spoken = (
                    "आपका सुबह का चेक-इन अभी बाकी है। आप चाहें तो मुझे 'मेरा चेक-इन कर दो' कह सकते हैं या चेक-इन बटन दबा सकते हैं।"
                    if lang == "hi"
                    else "Your morning check-in is still pending (missed scheduled window). Would you like me to check you in now?"
                )
            else:
                spoken = (
                    "आपका चेक-इन अभी बाकी है। आप कभी भी बड़ा चेक-इन बटन दबा सकते हैं।"
                    if lang == "hi"
                    else "Your check-in is still pending. You can tap Check In anytime."
                )
            return {
                "agent_used": "Check-in Monitor Agent",
                "requires_confirmation": False,
                "action": "scroll_checkin",
                "response_type": "checkin_status",
                "spoken_text": spoken,
                "data": {"status": morning.status if morning else "none"},
                "activity_status": "completed",
            }

        # ------------------------------------------------------------------
        # 12. MEDICINE_REMINDER (DB medication tasks only — never prescribes!)
        # ------------------------------------------------------------------
        if intent == "MEDICINE_REMINDER":
            med_tasks = (
                db.query(Task)
                .filter(
                    Task.elderly_id == elderly_id,
                    Task.category == "medication",
                    Task.status != "Cancelled",
                )
                .order_by(Task.due_at.asc())
                .all()
            )
            if med_tasks:
                t = next((x for x in med_tasks if x.status != "Verified Completed"), med_tasks[0])
                title_local = (t.title_hi or t.title) if lang == "hi" else t.title
                spoken = (
                    f"दवाई से जुड़ा कार्य: '{title_local}' ({t.assigned_to.full_name if t.assigned_to else 'केयरगिवर'})। स्थिति: {STATUS_LABELS_HI.get(t.status, t.status)}। दवाई की सही खुराक के लिए हमेशा अपने डॉक्टर की सलाह मानें।"
                    if lang == "hi"
                    else f"Your medication task is '{t.title}' assigned to {t.assigned_to.full_name if t.assigned_to else 'caregiver'} — status: {t.status}. Always follow your doctor's prescription for dosage."
                )
                items = [
                    {
                        "id": x.id,
                        "title": x.title,
                        "title_hi": x.title_hi or x.title,
                        "status": x.status,
                        "assigned_to_name": x.assigned_to.full_name if x.assigned_to else "",
                    }
                    for x in med_tasks
                ]
            else:
                spoken = (
                    "अभी कोई अलग दवाई रिमाइंडर दर्ज नहीं है। दवाई के समय या खुराक के लिए अपने डॉक्टर से सलाह लें।"
                    if lang == "hi"
                    else "No medication task is currently scheduled in your list. Please follow your doctor's written prescription or ask your daughter to add a reminder."
                )
                items = []
            return {
                "agent_used": "Care Coordination Agent",
                "requires_confirmation": False,
                "action": "scroll_tasks",
                "response_type": "tasks",
                "spoken_text": spoken,
                "disclaimer": "Reminder only — never changes or prescribes medication. Follow your doctor's advice.",
                "data": {"tasks": items},
                "activity_status": "completed",
            }

        # ------------------------------------------------------------------
        # 13. OTP_VERIFICATION (NEVER reads raw OTP aloud or exposes it!)
        # ------------------------------------------------------------------
        if intent == "OTP_VERIFICATION":
            awaiting = (
                db.query(Task)
                .filter(Task.elderly_id == elderly_id, Task.status.in_(["Awaiting Verification", "Verification Failed"]))
                .all()
            )
            if awaiting:
                t = awaiting[0]
                spoken = (
                    f"आपकी पुष्टि के लिए {len(awaiting)} काम बाकी है: {t.title_hi or t.title}। सुरक्षा के लिए मैं कोड बोलकर नहीं पढ़ूँगा — कृपया अपने निजी एसएमएस इनबॉक्स में देखें।"
                    if lang == "hi"
                    else f"There is {len(awaiting)} visit waiting for your confirmation: {t.title}. For safety, I do not read OTP codes aloud — please check your private SMS inbox on screen."
                )
            else:
                spoken = (
                    "अभी किसी काम के लिए ओटीपी पुष्टि बाकी नहीं है।"
                    if lang == "hi"
                    else "There are no visits waiting for OTP confirmation right now."
                )
            return {
                "agent_used": "Task Verification Agent",
                "requires_confirmation": False,
                "action": "scroll_otp_section",
                "response_type": "otp_info",
                "spoken_text": spoken,
                "data": {"awaiting_count": len(awaiting)},
                "activity_status": "completed",
            }

        # ------------------------------------------------------------------
        # 14. CHECK_DAILY_TASKS
        # ------------------------------------------------------------------
        if intent == "CHECK_DAILY_TASKS":
            tasks = (
                db.query(Task)
                .filter(Task.elderly_id == elderly_id, Task.status != "Cancelled")
                .order_by(Task.scheduled_at.asc())
                .all()
            )
            pending_tasks = [t for t in tasks if t.status != "Verified Completed"]
            completed_tasks = [t for t in tasks if t.status == "Verified Completed"]
            checkins_pending = (
                db.query(CheckIn)
                .filter(CheckIn.elderly_id == elderly_id, CheckIn.status.in_(["pending", "missed"]))
                .count()
            )
            if not pending_tasks and checkins_pending == 0:
                spoken = (
                    f"अच्छी खबर है, {elderly_name}। आज के सभी काम पूरे हो चुके हैं।"
                    if lang == "hi"
                    else f"Good news, {elderly_name}. All your tasks and check-ins for today are completed."
                )
            else:
                names = ", ".join((t.title_hi or t.title) if lang == "hi" else t.title for t in pending_tasks[:3])
                spoken = (
                    f"नमस्ते {elderly_name}। आपके {checkins_pending} चेक-इन और {len(pending_tasks)} सक्रिय काम हैं"
                    + (f": {names}।" if names else "।")
                    + (f" ({len(completed_tasks)} काम पूरे सत्यापित हैं।)" if completed_tasks else "")
                    if lang == "hi"
                    else f"Hello {elderly_name}. You have {checkins_pending} pending check-in(s) and {len(pending_tasks)} active task(s)"
                    + (f": {names}." if names else ".")
                    + (f" ({len(completed_tasks)} verified completed.)" if completed_tasks else "")
                )
            return {
                "agent_used": "Care Coordination Agent",
                "requires_confirmation": False,
                "action": "scroll_tasks",
                "response_type": "tasks",
                "spoken_text": spoken,
                "data": {
                    "task_count": len(pending_tasks),
                    "completed_count": len(completed_tasks),
                    "pending_checkins": checkins_pending,
                    "tasks": [
                        {
                            "id": x.id,
                            "title": x.title,
                            "title_hi": x.title_hi or x.title,
                            "status": x.status,
                            "assigned_to_name": x.assigned_to.full_name if x.assigned_to else "",
                            "scheduled_at": x.scheduled_at.isoformat(),
                        }
                        for x in tasks[:6]
                    ],
                },
                "activity_status": "completed",
            }

        # ------------------------------------------------------------------
        # 14b. PLATFORM_HELP (CareCircle usage & Neighbour visit guidance)
        # ------------------------------------------------------------------
        if intent == "PLATFORM_HELP":
            topic = ext.get("help_topic") or ""
            if _matches(topic, ["otp", "verify", "ओटीपी", "पुष्टि"]):
                spoken = (
                    "जब पड़ोसी काम पूरा होने पर 'कार्य पूरा हुआ (Mark as Done)' दबाते हैं, तो आपके निजी फोन/इनबॉक्स में 6 अंकों का ओटीपी आता है। जब आप उसे अपने डैशबोर्ड पर डालकर 'Verify OTP' दबाते हैं, तभी काम 'Verified & Completed' होता है। यह कोड 5 मिनट तक मान्य रहता है।"
                    if lang == "hi"
                    else "When a Neighbour finishes a visit and taps 'Mark as Done', a 6-digit OTP is sent privately to your registered phone (or Demo SMS Inbox in Demo Mode). The task stays 'Pending Patient Verification' until you enter the OTP and press 'Verify OTP'. Each code expires in 5 minutes, allows up to 5 attempts, and works only once."
                )
            elif _matches(topic, ["request a neighbour", "request a neighbor", "how do i request", "how to request", "पड़ोसी की मुलाकात कैसे", "कैसे अनुरोध"]):
                spoken = (
                    "पड़ोसी की मुलाकात के लिए आप 'परिवार (Family)' टैब से अपनी बेटी को कॉल कर सकते हैं या 'मैं ठीक हूँ' चेक-इन के नीचे 'कृपया मुझे कॉल करें' दबा सकते हैं। परिवार सदस्य डैशबोर्ड से पड़ोसी को नया काम सौंप सकते हैं, और काम पूरा होने पर आप ओटीपी से पुष्टि करते हैं।"
                    if lang == "hi"
                    else "To request a Neighbour visit, tap 'Family' to call your daughter/family coordinator, or tap 'Please Call Me' on your Home screen. Your family coordinator assigns the visit to an approved Neighbour, who marks it done and triggers your OTP verification once the visit finishes."
                )
            else:
                spoken = (
                    "द केयर सर्कल आपको, आपके परिवार, पड़ोसी और डॉक्टर को जोड़ता है। यहाँ आप रोज़ चेक-इन कर सकते हैं, पड़ोसी के काम की ओटीपी पुष्टि कर सकते हैं, डॉक्टर का खाली समय जांचकर अपॉइंटमेंट बुक कर सकते हैं और आपातकाल में 108 पर कॉल कर सकते हैं।"
                    if lang == "hi"
                    else "The Care Circle connects you, your family, your assigned Neighbour, and your family doctor. You can complete daily check-ins, confirm Neighbour visits securely with OTP, check doctor availability before booking appointments, look up public hospitals, and call 108 in emergencies."
                )
            return {
                "agent_used": "Care Assistant",
                "requires_confirmation": False,
                "action": "none",
                "response_type": "text",
                "spoken_text": spoken,
                "data": {"topic": "platform_help"},
                "activity_status": "completed",
            }

        # ------------------------------------------------------------------
        # 15. GENERAL_CONVERSATION (OpenAI LLM -> Live Olostep Answers -> Honest fallback)
        # ------------------------------------------------------------------
        llm_reply = ext.get("llm_reply")
        if llm_reply:
            return {
                "agent_used": "Care Assistant",
                "requires_confirmation": False,
                "action": "none",
                "response_type": "ai_answer",
                "spoken_text": llm_reply,
                "disclaimer": (
                    "मैं डॉक्टर नहीं हूँ। आपातकाल या गंभीर लक्षणों में तुरंत 108 या डॉक्टर से संपर्क करें।"
                    if lang == "hi"
                    else "I am not a doctor. For emergencies or serious symptoms, please call 108 or consult a qualified medical professional."
                ),
                "data": {"provider": "openai"},
                "activity_status": "completed",
            }

        raw_msg = state["transcript"].strip()
        lower_msg = raw_msg.lower().strip("!.?। ")
        simple_greetings = {
            "hi", "hello", "hey", "namaste", "good morning", "good afternoon", "good evening",
            "नमस्ते", "हैलो", "हाय", "सुप्रभात", "शुभ संध्या", "thanks", "thank you", "धन्यवाद",
        }
        if not lower_msg or lower_msg in simple_greetings:
            spoken = (
                f"नमस्ते {elderly_name}! मैं आपका केयर असिस्टेंट हूँ। आप मुझसे अपने आज के काम, पड़ोसी की मुलाकात, डॉक्टर अपॉइंटमेंट, नजदीकी अस्पताल, चेक-इन, या कोई सामान्य स्वास्थ्य व सुरक्षा सवाल पूछ सकते हैं। आपातकाल में तुरंत 108 पर कॉल करें।"
                if lang == "hi"
                else f"Hello {elderly_name}! I am Care Assistant and I am here to help. You can ask about your daily tasks, Neighbour visits, doctor appointments (I check availability first), nearby hospitals, check-ins, or everyday wellness and safety questions. For emergencies, call 108 right away."
            )
            return {
                "agent_used": "Care Assistant",
                "requires_confirmation": False,
                "action": "none",
                "response_type": "text",
                "spoken_text": spoken,
                "data": {},
                "activity_status": "completed",
            }

        # Real live AI/source-backed answer via Olostep Answers (no fake hardcoded answers!)
        if is_olostep_configured():
            ans = answer_question(db, raw_msg, location="India")
            if ans.get("status") in ("success", "cached") and ans.get("answer"):
                return {
                    "agent_used": "Care Intelligence Agent",
                    "execution_mode": "langgraph_olostep_answers",
                    "requires_confirmation": False,
                    "action": "none",
                    "response_type": "ai_answer",
                    "spoken_text": ans["answer"],
                    "sources": [
                        {"title": s["url"], "url": s["url"], "is_official": s.get("is_official", False)}
                        for s in (ans.get("sources") or [])
                    ],
                    "retrieved_at": ans.get("retrieved_at"),
                    "source_mode": ans.get("source_mode"),
                    "disclaimer": (
                        "यह सामान्य जानकारी है — मैं डॉक्टर नहीं हूँ। आपातकाल में 108 पर कॉल करें।"
                        if lang == "hi"
                        else "General information only — I am not a doctor. For emergencies or serious symptoms, call 108 or a qualified doctor."
                    ),
                    "data": {"provider": "olostep_answers"},
                    "activity_status": "completed",
                }
            # Honest unavailability notice with retry allowed (never fabricate an AI answer!)
            err_detail = ans.get("error") or "External AI service is temporarily unavailable."
            return {
                "agent_used": "Care Assistant",
                "requires_confirmation": False,
                "action": "none",
                "response_type": "ai_unavailable",
                "spoken_text": (
                    f"माफ़ कीजिए, अभी लाइव AI उत्तर सेवा उपलब्ध नहीं हो पा रही है। कृपया दोबारा प्रयास करें या अपने काम, अपॉइंटमेंट और अस्पताल के बारे में पूछें।"
                    if lang == "hi"
                    else f"Sorry, the live AI response service is temporarily unavailable ({err_detail}). Please tap Retry, or ask about your tasks, Neighbour visits, appointments, check-ins, or emergency help."
                ),
                "data": {"ai_unavailable": True, "retry_allowed": True, "error": err_detail},
                "activity_status": "fallback",
            }

        # Neither OpenAI nor Olostep configured — honest message (no fake AI answer!)
        return {
            "agent_used": "Care Assistant",
            "requires_confirmation": False,
            "action": "none",
            "response_type": "ai_unavailable",
            "spoken_text": (
                "अभी कोई बाहरी AI सेवा (OpenAI या Olostep) कॉन्फ़िगर नहीं है। फिर भी आप मुझसे अपने काम, पड़ोसी की मुलाकात, डॉक्टर अपॉइंटमेंट, चेक-इन और आपातकालीन मदद (108) के बारे में पूछ सकते हैं।"
                if lang == "hi"
                else "No external AI service (OpenAI or Olostep) is currently configured on the server. You can still ask me about your daily tasks, Neighbour visits, doctor appointments, check-ins, or Emergency Help (108)."
            ),
            "data": {"ai_unavailable": True, "retry_allowed": False},
            "activity_status": "fallback",
        }

    def record_activity_node(state: AssistantState) -> dict[str, Any]:
        # Persist Care Assistant history for family visibility (never storing raw OTPs)
        safe_meta = {
            "response_type": state.get("response_type"),
            "source_mode": state.get("source_mode"),
            "sources_count": len(state.get("sources") or []),
            "requires_confirmation": state.get("requires_confirmation", False),
        }
        row = CareAssistantActivity(
            user_id=user.id,
            elderly_id=elderly_id,
            transcript=state["transcript"][:500],
            language=state.get("language", "en"),
            intent=state.get("intent", "GENERAL_CONVERSATION"),
            agent_used=state.get("agent_used", "Care Assistant"),
            execution_mode=state.get("execution_mode", "langgraph_rule_based"),
            action_taken=state.get("action", "none"),
            response_text=(state.get("spoken_text") or "")[:1000],
            requires_confirmation=bool(state.get("requires_confirmation")),
            confirmed=bool(state.get("confirmed")),
            status=state.get("activity_status", "completed"),
            metadata_json=json.dumps(safe_meta),
        )
        db.add(row)
        db.flush()
        return {"activity_id": row.id}

    return {
        "recognize_intent": recognize_intent_node,
        "check_permissions": check_permissions_node,
        "execute_action": execute_action_node,
        "record_activity": record_activity_node,
    }


def run_care_assistant_graph(
    db: Session,
    *,
    user: User,
    transcript: str,
    language: str = "en",
    confirmed: bool = False,
    pending_intent: str | None = None,
    pending_payload: dict[str, Any] | None = None,
    location: str | None = None,
) -> dict[str, Any]:
    """Compiles and executes the Care Assistant LangGraph StateGraph."""
    nodes = _build_assistant_nodes(db, user)
    builder = StateGraph(AssistantState)
    builder.add_node("recognize_intent", nodes["recognize_intent"])
    builder.add_node("check_permissions", nodes["check_permissions"])
    builder.add_node("execute_action", nodes["execute_action"])
    builder.add_node("record_activity", nodes["record_activity"])

    builder.add_edge(START, "recognize_intent")
    builder.add_edge("recognize_intent", "check_permissions")
    builder.add_edge("check_permissions", "execute_action")
    builder.add_edge("execute_action", "record_activity")
    builder.add_edge("record_activity", END)

    compiled = builder.compile()
    final_state = compiled.invoke(
        {
            "transcript": transcript,
            "language": language,
            "confirmed": confirmed,
            "pending_intent": pending_intent,
            "pending_payload": pending_payload or {},
            "location": location,
        }
    )

    intent = final_state.get("intent", "GENERAL_CONVERSATION")
    return {
        "intent": intent,
        "legacy_intent": LEGACY_INTENT_MAP.get(intent, "unknown"),
        "requires_confirmation": bool(final_state.get("requires_confirmation")),
        "pending_action": final_state.get("pending_action"),
        "action": final_state.get("action", "none"),
        "language": final_state.get("language", language),
        "spoken_text": final_state.get("spoken_text", ""),
        "confirm_label": final_state.get("confirm_label", ""),
        "cancel_label": final_state.get("cancel_label", ""),
        "response_type": final_state.get("response_type", "text"),
        "agent_used": final_state.get("agent_used", "Care Assistant"),
        "execution_mode": final_state.get("execution_mode", "langgraph_rule_based"),
        "sources": final_state.get("sources") or [],
        "retrieved_at": final_state.get("retrieved_at"),
        "source_mode": final_state.get("source_mode"),
        "disclaimer": final_state.get("disclaimer"),
        "data": final_state.get("data") or {},
        "activity_id": final_state.get("activity_id"),
    }
