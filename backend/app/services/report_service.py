import csv
import io
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from ..models import Alert, Appointment, CheckIn, ElderlyProfile, EmergencyEvent, Task, User


def build_daily_report(db: Session, elderly_id: int) -> dict:
    elderly = db.query(User).filter(User.id == elderly_id).first()
    profile = db.query(ElderlyProfile).filter(ElderlyProfile.user_id == elderly_id).first()

    checkins = db.query(CheckIn).filter(CheckIn.elderly_id == elderly_id).all()
    tasks = db.query(Task).filter(Task.elderly_id == elderly_id).all()
    alerts = db.query(Alert).filter(Alert.elderly_id == elderly_id).all()
    appointments = db.query(Appointment).filter(Appointment.elderly_id == elderly_id).all()
    emergencies = db.query(EmergencyEvent).filter(EmergencyEvent.elderly_id == elderly_id).all()

    total_checkins = len(checkins)
    completed_checkins = sum(1 for c in checkins if c.status == "completed")
    missed_checkins = sum(1 for c in checkins if c.status == "missed")

    tasks_assigned = len(tasks)
    tasks_accepted = sum(
        1
        for t in tasks
        if t.status in ("Accepted", "In Progress", "Awaiting Verification", "Verified Completed")
    )
    tasks_verified = sum(1 for t in tasks if t.status == "Verified Completed")
    tasks_awaiting = sum(1 for t in tasks if t.status == "Awaiting Verification")
    tasks_overdue = sum(1 for t in tasks if t.status == "Overdue")
    tasks_failed = sum(1 for t in tasks if t.status == "Verification Failed")

    emergency_alerts = sum(1 for a in alerts if a.level in ("emergency", "urgent"))
    open_alerts = sum(1 for a in alerts if a.status != "resolved")

    recommendations = []
    if missed_checkins > 0:
        recommendations.append(
            f"Follow up on {missed_checkins} missed check-in(s) with a warm phone call before escalating."
        )
    if tasks_awaiting > 0:
        recommendations.append(
            f"Assist {profile.display_name if profile else 'elderly resident'} with {tasks_awaiting} task(s) awaiting OTP verification."
        )
    if tasks_overdue > 0:
        recommendations.append(
            f"Reassign or check status of {tasks_overdue} overdue care responsibility(ies)."
        )
    if tasks_failed > 0:
        recommendations.append(
            f"Review {tasks_failed} task(s) with failed verification via audited family review."
        )
    if not recommendations:
        recommendations.append("All scheduled responsibilities are on track. Continue routine check-ins.")

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elderly_name": profile.display_name if profile else (elderly.full_name if elderly else "Resident"),
        "city": profile.city if profile else "Nagpur",
        "check_ins": {
            "total": total_checkins,
            "completed": completed_checkins,
            "missed": missed_checkins,
            "pending": total_checkins - completed_checkins - missed_checkins,
        },
        "tasks": {
            "assigned": tasks_assigned,
            "accepted": tasks_accepted,
            "verified_completed": tasks_verified,
            "pending_verification": tasks_awaiting,
            "overdue": tasks_overdue,
            "verification_failed": tasks_failed,
            "by_status": _count_by(tasks, "status"),
        },
        "alerts": {
            "total": len(alerts),
            "open": open_alerts,
            "urgent_or_emergency": emergency_alerts,
            "emergency_events_logged": len(emergencies),
        },
        "appointments": [
            {
                "id": a.id,
                "scheduled_date": a.scheduled_date,
                "scheduled_time": a.scheduled_time,
                "reason": a.reason,
                "status": a.status,
            }
            for a in appointments
        ],
        "recommended_actions": recommendations,
    }


def export_report_csv(report: dict) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Section", "Metric", "Value"])
    writer.writerow(["Summary", "Resident", report["elderly_name"]])
    writer.writerow(["Summary", "City", report["city"]])
    writer.writerow(["Summary", "Generated At", report["generated_at"]])
    for k, v in report["check_ins"].items():
        writer.writerow(["Check-ins", k, v])
    for k, v in report["tasks"].items():
        if isinstance(v, (int, float, str)):
            writer.writerow(["Tasks", k, v])
    for k, v in report["alerts"].items():
        writer.writerow(["Alerts", k, v])
    for i, rec in enumerate(report["recommended_actions"], start=1):
        writer.writerow(["Recommendations", f"Action {i}", rec])
    return output.getvalue()


def _count_by(items: list, attr: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        val = getattr(item, attr, "Unknown")
        counts[val] = counts.get(val, 0) + 1
    return counts
