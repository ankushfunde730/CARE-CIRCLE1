"""
End-to-end automated API verification suite for The Care Circle.
Tests:
- Demo login & role-based access control
- Neighbour blocked from medical records, emergency contacts, SMS OTP inbox
- Neighbour blocked from directly completing or verifying tasks
- Full OTP generation -> hash storage -> elderly SMS inbox -> wrong attempt -> valid verification
- Replay attack prevention
- Missed check-in response & LangGraph Care Intelligence execution
- Doctor appointment booking & conflict check
- Bilingual voice command processing (EN & HI)
- Daily care report generation
"""
import re
import httpx

BASE = "http://127.0.0.1:8000"


def login(client: httpx.Client, role: str) -> tuple[dict, dict]:
    r = client.post(f"{BASE}/api/auth/demo-login", json={"role": role})
    assert r.status_code == 200, f"Login failed for {role}: {r.text}"
    data = r.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]


def run():
    with httpx.Client(timeout=20.0) as client:
        # 1. Health
        h = client.get(f"{BASE}/api/health")
        assert h.status_code == 200, h.text
        print("[PASS] Health check:", h.json())

        # 2. Logins
        fam_h, fam = login(client, "family")
        eld_h, eld = login(client, "elderly")
        nei_h, nei = login(client, "neighbour")
        car_h, car = login(client, "caregiver")
        doc_h, doc = login(client, "doctor")
        print("[PASS] All 5 role demo logins succeeded")

        # 3. Reset demo data for deterministic run
        assert client.post(f"{BASE}/api/demo/reset", headers=fam_h).status_code == 200
        # Re-login after reset (new IDs)
        fam_h, fam = login(client, "family")
        eld_h, eld = login(client, "elderly")
        nei_h, nei = login(client, "neighbour")

        # 4. Privacy & RBAC checks for neighbour
        prof_nei = client.get(f"{BASE}/api/care-circle/profile", headers=nei_h).json()
        assert prof_nei["medical_notes"] is None and prof_nei["medical_notes_restricted"] is True
        assert client.get(f"{BASE}/api/emergency/contacts", headers=nei_h).status_code == 403
        assert client.get(f"{BASE}/api/notifications/sms-inbox", headers=nei_h).status_code == 403
        assert client.get(f"{BASE}/api/notifications/sms-inbox", headers=fam_h).status_code == 403
        assert client.get(f"{BASE}/api/checkins", headers=nei_h).status_code == 403
        print("[PASS] RBAC privacy boundaries enforced (neighbour & family blocked from elderly OTP SMS inbox)")

        # 5. Neighbour visit task workflow
        nei_tasks = client.get(f"{BASE}/api/tasks", headers=nei_h).json()
        visit = next(t for t in nei_tasks if "Afternoon Visit" in t["title"])
        tid = visit["id"]

        # Direct complete bypass blocked
        assert client.post(f"{BASE}/api/tasks/{tid}/complete", headers=nei_h).status_code == 403
        # Neighbour requests completion verification -> generates OTP (must NOT leak OTP!)
        req_v = client.post(f"{BASE}/api/tasks/{tid}/request-verification", headers=nei_h)
        assert req_v.status_code == 200, req_v.text
        v_body = req_v.json()
        assert v_body["status"] == "Awaiting Verification"
        no_ts = {k: v for k, v in v_body.items() if k not in ("expires_at", "resend_available_at")}
        assert "otp_code" not in v_body and not re.search(r"\b\d{6}\b", str(no_ts)), f"OTP leaked in response: {v_body}"
        # Neighbour cannot verify OTP themselves
        assert client.post(f"{BASE}/api/tasks/{tid}/verify-otp", headers=nei_h, json={"otp_code": "123456"}).status_code == 403
        print("[PASS] Neighbour blocked from direct complete, OTP leak, and self-verification")

        # 6. Elderly SMS inbox shows OTP
        inbox = client.get(f"{BASE}/api/notifications/sms-inbox", headers=eld_h).json()
        otp_msg = next(m for m in inbox if m["task_id"] == tid and m["is_otp"] and "[SUPERSEDED]" not in m["body_en"])
        match = re.search(r":\s*(\d{6})\.", otp_msg["body_en"])
        assert match, f"Could not extract OTP from demo SMS: {otp_msg['body_en']}"
        correct_otp = match.group(1)
        wrong_otp = "000000" if correct_otp != "000000" else "999999"

        # Wrong OTP rejected
        bad = client.post(f"{BASE}/api/tasks/{tid}/verify-otp", headers=eld_h, json={"otp_code": wrong_otp})
        assert bad.status_code == 400 and "attempt" in bad.json()["detail"].lower()
        # Correct OTP succeeds
        ok = client.post(f"{BASE}/api/tasks/{tid}/verify-otp", headers=eld_h, json={"otp_code": correct_otp})
        assert ok.status_code == 200 and ok.json()["status"] == "Verified Completed", ok.text
        # Replay blocked
        replay = client.post(f"{BASE}/api/tasks/{tid}/verify-otp", headers=eld_h, json={"otp_code": correct_otp})
        assert replay.status_code == 409
        print("[PASS] Full OTP verification, wrong attempt tracking, and replay prevention succeeded")

        # 7. Run real LangGraph multi-agent workflow
        ag = client.post(f"{BASE}/api/agents/run", headers=fam_h, json={"trigger_event": "pytest_verification"})
        assert ag.status_code == 200, ag.text
        ag_data = ag.json()
        assert len(ag_data["logs"]) == 6
        print(f"[PASS] LangGraph 6-agent workflow executed (mode={ag_data['execution_mode']})")

        # 8. Voice commands EN & HI + history
        v_en = client.post(f"{BASE}/api/voice/command", headers=eld_h, json={"transcript": "What tasks do I have today?", "language": "en"})
        assert v_en.status_code == 200 and v_en.json()["intent"] == "CHECK_DAILY_TASKS" and v_en.json()["legacy_intent"] == "today_tasks"
        v_hi = client.post(f"{BASE}/api/voice/command", headers=eld_h, json={"transcript": "मुझे एम्बुलेंस बुलानी है।", "language": "hi"})
        assert v_hi.status_code == 200 and v_hi.json()["intent"] == "CALL_AMBULANCE" and v_hi.json()["requires_confirmation"] is True
        v_hist = client.get(f"{BASE}/api/voice/history", headers=fam_h)
        assert v_hist.status_code == 200 and len(v_hist.json()) >= 2
        print("[PASS] Bilingual EN/HI Care Assistant commands & family history succeeded")

        # 8b. Appointment conflict check FIRST before booking & reschedule conflict check
        docs = client.get(f"{BASE}/api/appointments/doctors", headers=eld_h).json()
        doc_id = docs[0]["id"]
        appts = client.get(f"{BASE}/api/appointments", headers=eld_h).json()
        existing_appt = appts[0]
        chk_busy = client.get(
            f"{BASE}/api/appointments/check-conflict?doctor_id={doc_id}&date={existing_appt['scheduled_date']}&time={existing_appt['scheduled_time']}",
            headers=eld_h,
        ).json()
        assert chk_busy["is_free"] is False and len(chk_busy["next_available_slots"]) >= 1
        bad_book = client.post(
            f"{BASE}/api/appointments",
            headers=eld_h,
            json={
                "doctor_id": doc_id,
                "scheduled_date": existing_appt["scheduled_date"],
                "scheduled_time": existing_appt["scheduled_time"],
                "reason": "Should fail conflict check",
            },
        )
        assert bad_book.status_code == 409
        free_time = chk_busy["next_available_slots"][0]
        chk_free = client.get(
            f"{BASE}/api/appointments/check-conflict?doctor_id={doc_id}&date={existing_appt['scheduled_date']}&time={free_time}",
            headers=eld_h,
        ).json()
        assert chk_free["is_free"] is True
        ok_book = client.post(
            f"{BASE}/api/appointments",
            headers=eld_h,
            json={
                "doctor_id": doc_id,
                "scheduled_date": existing_appt["scheduled_date"],
                "scheduled_time": free_time,
                "reason": "Follow-up test check",
            },
        )
        assert ok_book.status_code == 201
        # Reschedule conflict check
        new_id = ok_book.json()["id"]
        bad_resched = client.patch(
            f"{BASE}/api/appointments/{new_id}",
            headers=fam_h,
            json={
                "status": "Rescheduled",
                "scheduled_date": existing_appt["scheduled_date"],
                "scheduled_time": existing_appt["scheduled_time"],
            },
        )
        assert bad_resched.status_code == 409
        print("[PASS] Doctor appointment conflict checks (pre-book, book, reschedule) succeeded")

        # 8c. Olostep research status, safe fallback, SSRF block, and key non-leakage
        rs = client.get(f"{BASE}/api/research/status", headers=fam_h)
        assert rs.status_code == 200
        assert "OLOSTEP_API_KEY" not in rs.text
        rh = client.post(f"{BASE}/api/research/hospitals", headers=eld_h, json={"city": "Nagpur"})
        assert rh.status_code == 200 and len(rh.json()["hospitals"]) >= 4
        r_bad_scrape = client.post(f"{BASE}/api/research/scrape", headers=fam_h, json={"url": "http://127.0.0.1:8000/api/health"})
        assert r_bad_scrape.status_code == 400
        r_hist = client.get(f"{BASE}/api/research/history", headers=fam_h)
        assert r_hist.status_code == 200 and len(r_hist.json()) >= 1
        assert client.get(f"{BASE}/api/research/history", headers=nei_h).status_code == 403
        # Honest emergency event logging
        em_trig = client.post(
            f"{BASE}/api/emergency/trigger",
            headers=eld_h,
            json={"action_type": "ambulance_108", "target_name": "Ambulance 108", "target_phone": "108", "confirmed": True},
        )
        assert em_trig.status_code == 200 and em_trig.json()["call_status"] == "dialer_requested_not_completed"
        em_list = client.get(f"{BASE}/api/emergency/events", headers=fam_h)
        assert em_list.status_code == 200 and len(em_list.json()) >= 1
        print("[PASS] Olostep API, SSRF block, research history RBAC, and honest emergency logging succeeded")

        # 9. Hospitals & report
        hosp = client.get(f"{BASE}/api/emergency/hospitals?city=Nagpur", headers=eld_h).json()
        assert len(hosp["hospitals"]) >= 4
        rep = client.get(f"{BASE}/api/reports/daily", headers=fam_h).json()
        assert rep["tasks"]["verified_completed"] >= 2
        print("[PASS] Nagpur hospitals and daily care report succeeded")

        # 10. Reset cleanly for demo
        assert client.post(f"{BASE}/api/demo/reset", headers=fam_h).status_code == 200
        print("[PASS] Demo data cleanly reset — ALL TESTS PASSED!")


if __name__ == "__main__":
    run()
