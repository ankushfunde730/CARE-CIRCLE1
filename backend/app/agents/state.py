from typing import Any, TypedDict


class CareState(TypedDict, total=False):
    run_id: str
    trigger_event: str
    elderly_id: int
    focus_entity_id: int | None
    execution_mode: str
    missed_checkins: list[dict[str, Any]]
    repeated_missed_count: int
    overdue_tasks: list[dict[str, Any]]
    awaiting_verification_tasks: list[dict[str, Any]]
    expired_otp_tasks: list[dict[str, Any]]
    duplicate_warnings: list[str]
    privacy_findings: list[str]
    followups_created: list[str]
    alerts_created: list[dict[str, Any]]
    summary: str
    logs: list[dict[str, Any]]
