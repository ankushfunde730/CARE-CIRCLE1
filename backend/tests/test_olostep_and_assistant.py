"""
Focused test suite for:
- Olostep service (sanitization, SSRF guard, caching, live SDK mocking for search/scrape/answer,
  invalid API key, credits exhausted, timeout error handling, key non-leakage)
- Care Assistant LangGraph intents (EN & HI, all 5 demo scenarios, RBAC, honest call status)
- Doctor availability & conflict check BEFORE booking and rescheduling
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.models import Appointment, Task, User
from app.seed import seed_demo_data
from app.services.appointment_service import (
    book_appointment_checked,
    check_doctor_slot_conflict,
)
from app.services.voice_service import process_voice_command
from services import olostep_service as olo


def _reset_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    seed_demo_data(db, force_reset=True)
    return db


def test_olostep_privacy_and_ssrf_guards():
    dirty = "Find hospital for Rajesh Rao phone +91-98230-00101 email rajesh@carecircle.demo otp: 482910 my diabetes"
    clean = olo.sanitize_public_query(dirty)
    assert "rajesh" not in clean.lower(), clean
    assert "98230" not in clean, clean
    assert "482910" not in clean, clean
    assert "@" not in clean, clean
    assert "diabetes" not in clean.lower(), clean
    assert "hospital" in clean.lower(), clean

    for bad_url in (
        "http://localhost:8000/api/health",
        "http://127.0.0.1/secret",
        "http://192.168.1.1/admin",
        "file:///etc/passwd",
        "ftp://example.com/a",
    ):
        ok, _ = olo.validate_public_url(bad_url)
        assert not ok, f"Expected SSRF block for {bad_url}"

    ok, _ = olo.validate_public_url("https://aiimsnagpur.edu.in/")
    assert ok

    # Verify real Olostep client constructor works with installed SDK RetryStrategy
    if olo.OLOSTEP_SDK_AVAILABLE:
        with patch.object(settings, "OLOSTEP_API_KEY", "test-ctor-key"):
            real_client = olo._create_client()
            assert real_client is not None
    # Verify markdown link noise is stripped from untrusted snippets
    cleaned_md = olo._clean_untrusted_text("+ [Trauma Center](https://example.org/t) - **24x7** Emergency")
    assert "https://" not in cleaned_md and "Trauma Center" in cleaned_md and "**" not in cleaned_md
    print("[PASS] Olostep query sanitization, snippet cleaning, client ctor & SSRF URL guards passed")


def test_olostep_sdk_mocked_and_error_handling():
    db = _reset_db()
    elderly = db.query(User).filter(User.role == "elderly").first()

    # 1. Missing API key fallback
    with patch.object(settings, "OLOSTEP_API_KEY", ""):
        status = olo.get_olostep_status()
        assert status["ready"] is False and "api_key" not in str(status).lower().replace("api_key_configured", "")
        hosp_fb = olo.discover_hospitals(db, user=elderly, elderly_id=elderly.id, city="Nagpur", force_refresh=True)
        assert hosp_fb["source_mode"] == "verified_directory_fallback"
        assert len(hosp_fb["hospitals"]) >= 4
        assert "108" in hosp_fb["disclaimer"]
        assert "does NOT confirm real-time hospital bed" in hosp_fb["disclaimer"]

    # 2. Mocked live Olostep search + cache hit
    fake_search_res = SimpleNamespace(
        id="srch_123",
        credits_consumed=1,
        links=[
            {
                "title": "Some Blog Directory",
                "url": "https://example-blog.test/hospitals",
                "description": "General info without phone",
            },
            {
                "title": "AIIMS Nagpur Official",
                "url": "https://aiimsnagpur.edu.in/emergency",
                "description": "24x7 Emergency Department, Plot No. 2, MIHAN, Nagpur, Maharashtra 441108. Call +91-712-2352093",
                "markdown_content": "24x7 Emergency casualty trauma services at Plot No. 2 MIHAN Nagpur.",
            },
        ],
    )
    fake_scrape_res = SimpleNamespace(
        id="scr_123",
        credits_consumed=1,
        markdown_content="# AIIMS Nagpur\nOfficial Emergency Helpline +91-712-2352093",
    )
    fake_answer_res = SimpleNamespace(
        id="ans_123",
        json_content={"answer": "Elderline 14567 is the National Helpline for Senior Citizens in India."},
        sources=["https://elderline.dosje.gov.in/"],
    )

    fake_client = MagicMock()
    fake_client.searches.create.return_value = fake_search_res
    fake_client.scrapes.create.return_value = fake_scrape_res
    fake_client.answers.create.return_value = fake_answer_res

    with patch.object(settings, "OLOSTEP_API_KEY", "fake-test-key-never-exposed"), patch.object(
        olo, "_create_client", return_value=fake_client
    ):
        r1 = olo.discover_hospitals(db, user=elderly, elderly_id=elderly.id, city="Nagpur", force_refresh=True)
        assert r1["status"] == "success" and r1["source_mode"] == "olostep_live_search"
        # Official domain must be ranked first!
        assert r1["hospitals"][0]["is_official"] is True
        assert "aiimsnagpur.edu.in" in r1["hospitals"][0]["source_url"]
        assert "fake-test-key" not in str(r1)

        # Second call hits persistent SQLite cache (searches.create NOT called a second time)
        call_count_before = fake_client.searches.create.call_count
        r2 = olo.discover_hospitals(db, user=elderly, elderly_id=elderly.id, city="Nagpur", force_refresh=False)
        assert r2["status"] == "cached" and r2["cached"] is True
        assert fake_client.searches.create.call_count == call_count_before

        # Scrape works
        sc = olo.scrape_url(db, "https://aiimsnagpur.edu.in/", force_refresh=True)
        assert sc["status"] == "success" and "AIIMS Nagpur" in sc["markdown_content"]

        # Answers works
        gd = olo.research_elderly_guidelines(db, user=elderly, elderly_id=elderly.id, topic="Elderline 14567 India", force_refresh=True)
        assert gd["status"] == "success" and "14567" in gd["answer"]
        assert "NOT professional medical advice" in gd["disclaimer"]

        # Doctors & care services
        dd = olo.discover_doctors(db, user=elderly, elderly_id=elderly.id, specialty="cardiologist", city="Nagpur", force_refresh=True)
        assert dd["booking_availability_confirmed"] is False
        cs = olo.discover_care_services(db, user=elderly, elderly_id=elderly.id, service_type="physiotherapy", city="Nagpur", force_refresh=True)
        assert cs["status"] == "success"

    # 3. Error classifications (AuthFailed, CreditsExhausted, Timeout)
    if olo.OLOSTEP_SDK_AVAILABLE:
        for exc_obj, expected in (
            (olo.OlostepServerError_AuthFailed("simulated auth error"), "invalid_api_key"),
            (olo.OlostepServerError_CreditsExhausted("simulated credits error"), "credits_exhausted"),
            (olo.OlostepClientError_Timeout("simulated timeout", 20), "timeout_or_network"),
        ):
            bad_client = MagicMock()
            bad_client.searches.create.side_effect = exc_obj
            with patch.object(settings, "OLOSTEP_API_KEY", "bad-key"), patch.object(
                olo, "_create_client", return_value=bad_client
            ):
                err_res = olo.search_web(db, f"test {expected}", force_refresh=True)
                assert err_res["status"] == expected, f"Expected {expected}, got {err_res['status']}"
                assert "bad-key" not in str(err_res)

    db.close()
    print("[PASS] Olostep live SDK mocks, official ranking, caching, and error handling passed")


def test_care_assistant_intents_and_appointment_conflict():
    db = _reset_db()
    elderly = db.query(User).filter(User.role == "elderly").first()
    neighbour = db.query(User).filter(User.role == "neighbour").first()
    doctor = db.query(User).filter(User.role == "doctor").first()

    # Scenario 1: Hindi ambulance command -> confirm -> honest dialer status
    r_amb = process_voice_command(db, elderly, "मुझे एम्बुलेंस बुलानी है।", language="hi")
    assert r_amb["intent"] == "CALL_AMBULANCE" and r_amb["requires_confirmation"] is True
    assert "108" in r_amb["spoken_text"] and r_amb["language"] == "hi"
    r_amb_ok = process_voice_command(
        db, elderly, "मुझे एम्बुलेंस बुलानी है।", language="hi", confirmed=True, pending_intent="CALL_AMBULANCE"
    )
    assert r_amb_ok["action"] == "initiate_call"
    assert r_amb_ok["data"]["phone"] == "108"
    assert r_amb_ok["data"]["call_status"] == "dialer_requested_not_completed"

    # Scenario 4: Family call
    r_fam = process_voice_command(db, elderly, "Call my daughter", language="en")
    assert r_fam["intent"] == "CALL_FAMILY" and r_fam["requires_confirmation"] is True
    assert "+91-98230-00202" in r_fam["data"]["phone"]

    # Scenario 3: Daily tasks & Amit status distinction (Awaiting Verification != Verified Completed)
    r_tasks = process_voice_command(db, elderly, "What tasks do I have today?", language="en")
    assert r_tasks["intent"] == "CHECK_DAILY_TASKS" and r_tasks["data"]["task_count"] >= 1
    amit_task = db.query(Task).filter(Task.title.like("%Afternoon Visit%")).first()
    amit_task.status = "Awaiting Verification"
    db.flush()
    r_status = process_voice_command(db, elderly, "Has Amit completed today's visit?", language="en")
    assert r_status["intent"] == "TASK_STATUS"
    assert "NOT verified completed" in r_status["spoken_text"]

    # Check-in Hindi execution
    r_ci = process_voice_command(db, elderly, "मेरा चेक-इन कर दो।", language="hi")
    assert r_ci["intent"] == "CHECK_IN" and r_ci["requires_confirmation"] is True
    r_ci_ok = process_voice_command(
        db, elderly, "मेरा चेक-इन कर दो।", language="hi", confirmed=True, pending_intent="CHECK_IN", pending_payload={"perform_checkin": True}
    )
    assert r_ci_ok["response_type"] == "checkin_completed"

    # Doctor Appointment Conflict Check FIRST!
    existing = db.query(Appointment).filter(Appointment.doctor_id == doctor.id).first()
    busy_check = check_doctor_slot_conflict(db, doctor.id, existing.scheduled_date, existing.scheduled_time, viewer=elderly)
    assert busy_check["is_free"] is False
    assert len(busy_check["next_available_slots"]) >= 1

    # Care Assistant refuses busy slot & offers free slots!
    r_busy = process_voice_command(
        db, elderly, f"Book a doctor appointment on {existing.scheduled_date} at {existing.scheduled_time}", language="en"
    )
    assert r_busy["intent"] == "BOOK_APPOINTMENT"
    assert r_busy["response_type"] == "appointment_conflict"
    assert r_busy["requires_confirmation"] is False

    # Care Assistant checks free slot -> asks confirmation -> books cleanly!
    free_slot = busy_check["next_available_slots"][0]
    r_free = process_voice_command(
        db, elderly, f"Book a doctor appointment on {existing.scheduled_date} at {free_slot}", language="en"
    )
    assert r_free["intent"] == "BOOK_APPOINTMENT" and r_free["requires_confirmation"] is True
    assert r_free["data"]["is_free"] is True
    r_booked = process_voice_command(
        db,
        elderly,
        f"Book a doctor appointment on {existing.scheduled_date} at {free_slot}",
        language="en",
        confirmed=True,
        pending_intent="BOOK_APPOINTMENT",
        pending_payload=r_free["data"],
    )
    assert r_booked["response_type"] == "appointment_booked"

    # Re-booking same slot fails atomically with 409!
    ok_dup, _, meta = book_appointment_checked(
        db, doctor_id=doctor.id, scheduled_date=existing.scheduled_date, scheduled_time=free_slot, reason="dup", actor=elderly
    )
    assert ok_dup is False and meta["status_code"] == 409

    # RBAC check: neighbour cannot ask Care Assistant to call daughter or view appointments
    r_nei = process_voice_command(db, neighbour, "Call my daughter", language="en")
    assert r_nei["response_type"] == "permission_denied"

    # Medicine reminder, Guidelines, Hospitals, Care Services
    assert process_voice_command(db, elderly, "Remind me about my medicine", language="en")["intent"] == "MEDICINE_REMINDER"
    assert process_voice_command(db, elderly, "Find a nearby hospital", language="en")["intent"] == "FIND_HOSPITAL"
    assert process_voice_command(db, elderly, "Show me a physiotherapy centre in Nagpur", language="en")["intent"] == "FIND_CARE_SERVICE"
    assert process_voice_command(db, elderly, "Find the government senior citizen helpline information", language="en")["intent"] == "CARE_GUIDELINES"

    db.commit()
    db.close()
    print("[PASS] All Care Assistant EN/HI intents, conflict checks, and RBAC checks passed")


if __name__ == "__main__":
    test_olostep_privacy_and_ssrf_guards()
    test_olostep_sdk_mocked_and_error_handling()
    test_care_assistant_intents_and_appointment_conflict()
    print("ALL OLOSTEP & ASSISTANT TESTS PASSED!")
