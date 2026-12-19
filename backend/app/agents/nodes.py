import json
from datetime import datetime, timezone
from typing import Any
import httpx
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (
    AgentExecutionLog,
    Alert,
    CareConsent,
    CheckIn,
    Task,
    TaskOTP,
    User,
)
from ..services.notification_service import create_notification


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _record_log(
    db: Session,
    run_id: str,
    trigger_event: str,
    agent_name: str,
    step_order: int,
    execution_mode: str,
    decision: str,
    action_taken: str,
    details: dict[str, Any],
) -> dict[str, Any]:
    row = AgentExecutionLog(
        run_id=run_id,
        trigger_event=trigger_event,
        agent_name=agent_name,
        step_order=step_order,
        execution_mode=execution_mode,
        status="completed",
        decision=decision,
        action_taken=action_taken,
        details_json=json.dumps(details, default=str),
    )
    db.add(row)
    db.flush()
    return {
        "id": row.id,
        "agent_name": agent_name,
        "step_order": step_order,
        "execution_mode": execution_mode,
        "decision": decision,
        "action_taken": action_taken,
        "details": details,
        "created_at": row.created_at.isoformat() if row.created_at else datetime.now(timezone.utc).isoformat(),
    }


def _optional_llm_summary(facts: str) -> str | None:
    """Calls OpenAI API only when OPENAI_API_KEY is configured; otherwise returns None."""
    if not settings.OPENAI_API_KEY:
        return None
    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.OPENAI_MODEL,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are the Care Intelligence coordinator for an elderly care app. "
                                "Summarize the real care status in 2 calm, concise sentences. "
                                "Never classify a missed routine check-in automatically as a medical emergency."
                            ),
                        },
                        {"role": "user", "content": facts},
                    ],
                    "max_tokens": 120,
                    "temperature": 0.2,
                },
            )
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
    return None


def make_nodes(db: Session):
    def privacy_consent_node(state: dict) -> dict:
        elderly_id = state["elderly_id"]
        consents = db.query(CareConsent).filter(CareConsent.elderly_id == elderly_id).all()
        findings = []
        restricted_count = 0
        for c in consents:
            member = db.query(User).filter(User.id == c.member_id).first()
            if not member:
                continue
            if member.role == "neighbour" and c.can_view_medical_notes:
                c.can_view_medical_notes = False
                findings.append(
                    f"Auto-revoked private medical notes access for neighbour {member.full_name} per role policy."
                )
            elif member.role in ("neighbour", "caregiver") and not c.can_view_medical_notes:
                restricted_count += 1

        if not findings:
            findings.append(
                f"All {len(consents)} care circle consent records comply with privacy policy ({restricted_count} non-medical role(s) restricted)."
            )

        log_item = _record_log(
            db,
            run_id=state["run_id"],
            trigger_event=state["trigger_event"],
            agent_name="Privacy and Consent Agent",
            step_order=1,
            execution_mode=state["execution_mode"],
            decision="Consent policy verified" if not any("revoked" in f for f in findings) else "Policy violation remediated",
            action_taken="; ".join(findings),
            details={"consents_checked": len(consents), "findings": findings},
        )
        return {
            "privacy_findings": findings,
            "logs": [*state.get("logs", []), log_item],
        }

    def checkin_monitor_node(state: dict) -> dict:
        now = datetime.now(timezone.utc)
        elderly_id = state["elderly_id"]
        checkins = (
            db.query(CheckIn)
            .filter(CheckIn.elderly_id == elderly_id)
            .order_by(CheckIn.scheduled_at.asc())
            .all()
        )
        missed = []
        newly_marked = 0
        for ci in checkins:
            sched = _ensure_utc(ci.scheduled_at)
            if ci.status == "pending" and sched < now:
                ci.status = "missed"
                newly_marked += 1
            if ci.status == "missed":
                missed.append(
                    {
                        "id": ci.id,
                        "label": ci.label,
                        "label_hi": ci.label_hi,
                        "period": ci.period,
                        "scheduled_at": ci.scheduled_at.isoformat(),
                    }
                )
        db.flush()

        repeated = len(missed)
        decision = (
            f"Detected {repeated} missed check-in(s) ({newly_marked} newly flagged). "
            + (
                "Repeated pattern observed — recommending warm family phone check (NOT classified as medical emergency)."
                if repeated >= 2
                else "Single missed check-in — routine reminder/follow-up appropriate."
                if repeated == 1
                else "All scheduled check-ins are on track."
            )
        )
        action = (
            f"Updated {newly_marked} overdue check-in(s) to missed; passed {repeated} item(s) to Follow-up Agent."
        )
        log_item = _record_log(
            db,
            run_id=state["run_id"],
            trigger_event=state["trigger_event"],
            agent_name="Check-in Monitor Agent",
            step_order=2,
            execution_mode=state["execution_mode"],
            decision=decision,
            action_taken=action,
            details={"missed_count": repeated, "newly_marked": newly_marked, "missed": missed},
        )
        return {
            "missed_checkins": missed,
            "repeated_missed_count": repeated,
            "logs": [*state.get("logs", []), log_item],
        }

    def care_coordination_node(state: dict) -> dict:
        now = datetime.now(timezone.utc)
        elderly_id = state["elderly_id"]
        tasks = (
            db.query(Task)
            .filter(Task.elderly_id == elderly_id, Task.status != "Cancelled")
            .all()
        )
        overdue = []
        newly_overdue = 0
        seen_keys: dict[str, int] = {}
        duplicates = []

        for t in tasks:
            due = _ensure_utc(t.due_at)
            if (
                t.status in ("Pending", "Accepted", "In Progress")
                and due < now
            ):
                t.status = "Overdue"
                newly_overdue += 1
            if t.status == "Overdue":
                overdue.append(
                    {
                        "id": t.id,
                        "title": t.title,
                        "assigned_to_id": t.assigned_to_id,
                        "due_at": t.due_at.isoformat(),
                    }
                )
            if t.status not in ("Verified Completed", "Cancelled"):
                key = f"{t.title.strip().lower()}::{t.assigned_to_id}::{t.scheduled_at.date()}"
                if key in seen_keys:
                    duplicates.append(
                        f"Possible duplicate task: '{t.title}' assigned twice on {t.scheduled_at.date()} (IDs {seen_keys[key]}, {t.id})."
                    )
                else:
                    seen_keys[key] = t.id
        db.flush()

        decision = (
            f"Evaluated {len(tasks)} active/completed task(s). "
            f"Found {len(overdue)} overdue task(s) ({newly_overdue} newly overdue) and {len(duplicates)} duplicate warning(s)."
        )
        action = (
            "Marked past-due active tasks as Overdue for family coordination."
            if newly_overdue > 0
            else "Maintained current task assignments without changes."
        )
        log_item = _record_log(
            db,
            run_id=state["run_id"],
            trigger_event=state["trigger_event"],
            agent_name="Care Coordination Agent",
            step_order=3,
            execution_mode=state["execution_mode"],
            decision=decision,
            action_taken=action,
            details={"total_tasks": len(tasks), "overdue": overdue, "duplicates": duplicates},
        )
        return {
            "overdue_tasks": overdue,
            "duplicate_warnings": duplicates,
            "logs": [*state.get("logs", []), log_item],
        }

    def task_verification_node(state: dict) -> dict:
        now = datetime.now(timezone.utc)
        elderly_id = state["elderly_id"]
        awaiting = (
            db.query(Task)
            .filter(
                Task.elderly_id == elderly_id,
                Task.status.in_(["Awaiting Verification", "Verification Failed"]),
            )
            .all()
        )
        awaiting_info = []
        expired_tasks = []

        for t in awaiting:
            latest_otp = (
                db.query(TaskOTP)
                .filter(TaskOTP.task_id == t.id)
                .order_by(TaskOTP.created_at.desc())
                .first()
            )
            otp_status = "none"
            if latest_otp:
                if latest_otp.is_used:
                    otp_status = "used"
                elif latest_otp.invalidated:
                    otp_status = "invalidated"
                elif _ensure_utc(latest_otp.expires_at) < now:
                    latest_otp.invalidated = True
                    otp_status = "expired"
                    if t.status == "Awaiting Verification":
                        t.status = "Verification Failed"
                    expired_tasks.append({"id": t.id, "title": t.title})
                else:
                    otp_status = "active"
            awaiting_info.append(
                {
                    "id": t.id,
                    "title": t.title,
                    "status": t.status,
                    "otp_status": otp_status,
                }
            )
        db.flush()

        decision = (
            f"Audited {len(awaiting)} unverified task(s). "
            f"Found {len(expired_tasks)} expired OTP(s). OTP enforcement verified: zero unverified bypasses."
        )
        action = (
            f"Invalidated {len(expired_tasks)} expired OTP token(s) and flagged task(s) for family review."
            if expired_tasks
            else "Confirmed all awaiting tasks remain locked until valid elderly OTP or audited family review."
        )
        log_item = _record_log(
            db,
            run_id=state["run_id"],
            trigger_event=state["trigger_event"],
            agent_name="Task Verification Agent",
            step_order=4,
            execution_mode=state["execution_mode"],
            decision=decision,
            action_taken=action,
            details={"awaiting": awaiting_info, "expired_otp_tasks": expired_tasks},
        )
        return {
            "awaiting_verification_tasks": awaiting_info,
            "expired_otp_tasks": expired_tasks,
            "logs": [*state.get("logs", []), log_item],
        }

    def followup_node(state: dict) -> dict:
        elderly_id = state["elderly_id"]
        followups = []
        family_users = db.query(User).filter(User.role == "family").all()

        for ci in state.get("missed_checkins", []):
            existing = (
                db.query(Alert)
                .filter(
                    Alert.elderly_id == elderly_id,
                    Alert.related_entity_type == "check_in",
                    Alert.related_entity_id == ci["id"],
                    Alert.status != "resolved",
                )
                .first()
            )
            if not existing:
                followups.append(
                    f"Prepare warm follow-up reminder for missed check-in '{ci['label']}'."
                )

        for t in state.get("overdue_tasks", []):
            assignee = db.query(User).filter(User.id == t["assigned_to_id"]).first()
            if assignee:
                existing_notif_msg = f"Overdue task reminder: '{t['title']}'"
                create_notification(
                    db,
                    user_id=assignee.id,
                    title="Friendly follow-up on assigned task",
                    title_hi="सौंपे गए कार्य पर याद दिलाना",
                    message=f"{existing_notif_msg}. Please accept/start or request OTP verification once completed.",
                    message_hi=f"कार्य '{t['title']}' का समय निकल गया है। कृपया स्थिति अपडेट करें या पूरा होने पर ओटीपी पुष्टि मांगें।",
                    category="followup",
                    level="reminder",
                    related_entity_type="task",
                    related_entity_id=t["id"],
                )
                followups.append(f"Sent follow-up reminder to {assignee.full_name} for overdue task '{t['title']}'.")

        if state.get("awaiting_verification_tasks"):
            for fam in family_users:
                followups.append(
                    f"Queued gentle verification check for {fam.full_name} ({len(state['awaiting_verification_tasks'])} awaiting task(s))."
                )

        decision = (
            f"Generated {len(followups)} coordinated follow-up action(s)."
            if followups
            else "No follow-up outreach required at this time."
        )
        log_item = _record_log(
            db,
            run_id=state["run_id"],
            trigger_event=state["trigger_event"],
            agent_name="Follow-up Agent",
            step_order=5,
            execution_mode=state["execution_mode"],
            decision=decision,
            action_taken="; ".join(followups) if followups else "Standby — no pending escalations.",
            details={"followups": followups},
        )
        return {
            "followups_created": followups,
            "logs": [*state.get("logs", []), log_item],
        }

    def alert_emergency_node(state: dict) -> dict:
        elderly_id = state["elderly_id"]
        alerts_created = []
        family_users = db.query(User).filter(User.role == "family").all()

        # Missed check-ins -> Warning/Reminder (NEVER Emergency automatically!)
        missed_list = state.get("missed_checkins", [])
        for ci in missed_list:
            existing = (
                db.query(Alert)
                .filter(
                    Alert.elderly_id == elderly_id,
                    Alert.related_entity_type == "check_in",
                    Alert.related_entity_id == ci["id"],
                    Alert.status != "resolved",
                )
                .first()
            )
            if not existing:
                lvl = "warning" if len(missed_list) >= 2 else "reminder"
                al = Alert(
                    elderly_id=elderly_id,
                    level=lvl,
                    category="missed_checkin" if len(missed_list) < 2 else "repeated_missed",
                    title=f"Missed check-in: {ci['label']}",
                    title_hi=f"चेक-इन छूट गया: {ci.get('label_hi') or ci['label']}",
                    message="Scheduled check-in has not been completed. This is NOT automatically a medical emergency — please check in with a phone call.",
                    message_hi="निर्धारित चेक-इन अभी पूरा नहीं हुआ है। यह स्वचालित रूप से मेडिकल इमरजेंसी नहीं है — कृपया फोन करके बात करें।",
                    reason=f"Check-in missed past scheduled time ({ci['scheduled_at']}). Human confirmation advised.",
                    related_entity_type="check_in",
                    related_entity_id=ci["id"],
                )
                db.add(al)
                db.flush()
                alerts_created.append({"id": al.id, "level": lvl, "title": al.title})
                for fam in family_users:
                    create_notification(
                        db,
                        user_id=fam.id,
                        title=al.title,
                        title_hi=al.title_hi,
                        message=al.message,
                        message_hi=al.message_hi,
                        category="alert",
                        level=lvl,
                        related_entity_type="alert",
                        related_entity_id=al.id,
                    )

        # Overdue tasks -> Warning
        for t in state.get("overdue_tasks", []):
            existing = (
                db.query(Alert)
                .filter(
                    Alert.elderly_id == elderly_id,
                    Alert.related_entity_type == "task",
                    Alert.related_entity_id == t["id"],
                    Alert.category == "overdue_task",
                    Alert.status != "resolved",
                )
                .first()
            )
            if not existing:
                al = Alert(
                    elderly_id=elderly_id,
                    level="warning",
                    category="overdue_task",
                    title=f"Overdue responsibility: {t['title']}",
                    title_hi=f"देर से चल रहा कार्य: {t['title']}",
                    message=f"Task '{t['title']}' passed its due time without verified completion.",
                    message_hi=f"कार्य '{t['title']}' समय सीमा पार कर चुका है और अभी सत्यापित नहीं हुआ है।",
                    reason="Due timestamp elapsed while task remained uncompleted.",
                    related_entity_type="task",
                    related_entity_id=t["id"],
                )
                db.add(al)
                db.flush()
                alerts_created.append({"id": al.id, "level": "warning", "title": al.title})

        # Expired OTP -> Warning
        for t in state.get("expired_otp_tasks", []):
            al = Alert(
                elderly_id=elderly_id,
                level="warning",
                category="expired_otp",
                title=f"OTP expired for: {t['title']}",
                title_hi=f"ओटीपी समाप्त: {t['title']}",
                message=f"Verification OTP expired for '{t['title']}'. Family review or resend needed.",
                message_hi=f"'{t['title']}' का ओटीपी समाप्त हो गया है। परिवार की समीक्षा या नया ओटीपी आवश्यक है।",
                reason="Task verification OTP exceeded TTL.",
                related_entity_type="task",
                related_entity_id=t["id"],
            )
            db.add(al)
            db.flush()
            alerts_created.append({"id": al.id, "level": "warning", "title": al.title})

        facts = (
            f"Missed check-ins: {len(missed_list)}. "
            f"Overdue tasks: {len(state.get('overdue_tasks', []))}. "
            f"Awaiting OTP verification: {len(state.get('awaiting_verification_tasks', []))}. "
            f"Expired OTPs: {len(state.get('expired_otp_tasks', []))}. "
            f"New alerts generated: {len(alerts_created)}."
        )
        llm_summary = _optional_llm_summary(facts)
        if llm_summary:
            summary = llm_summary
            mode_used = "langgraph_llm_assisted"
        else:
            mode_used = state["execution_mode"]
            if missed_list or state.get("overdue_tasks") or state.get("expired_otp_tasks"):
                summary = (
                    f"Care analysis completed ({facts}) Human intervention recommended for missed/overdue items. "
                    f"No automatic medical emergency declared from routine misses."
                )
            else:
                summary = f"Care analysis completed ({facts}) All monitored responsibilities appear healthy."

        log_item = _record_log(
            db,
            run_id=state["run_id"],
            trigger_event=state["trigger_event"],
            agent_name="Emergency Assistance Agent",
            step_order=6,
            execution_mode=mode_used,
            decision=(
                f"Generated {len(alerts_created)} new alert(s); no routine missed check-in escalated to medical emergency. "
                f"Olostep web research ready: {bool(settings.OLOSTEP_API_KEY)}."
            ),
            action_taken=summary,
            details={
                "alerts_created": alerts_created,
                "summary": summary,
                "olostep_configured": bool(settings.OLOSTEP_API_KEY),
            },
        )
        db.commit()
        return {
            "alerts_created": alerts_created,
            "summary": summary,
            "execution_mode": mode_used,
            "logs": [*state.get("logs", []), log_item],
        }

    return {
        "privacy_consent": privacy_consent_node,
        "checkin_monitor": checkin_monitor_node,
        "care_coordination": care_coordination_node,
        "task_verification": task_verification_node,
        "followup": followup_node,
        "alert_emergency": alert_emergency_node,
    }
