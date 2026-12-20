"""User-owned medication, appointment, test reminders, and notification routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user, limiter
from app.schemas.reminders import (
    NotificationCategory,
    NotificationResponse,
    PushConfigResponse,
    PushSubscriptionRequest,
    ReminderCreateRequest,
    ReminderResponse,
)
from app.services.reminder_service import (
    create_reminders,
    create_reminders_from_schedule,
    delete_notification,
    delete_reminder,
    list_notifications,
    list_reminders,
    mark_notification_read,
    remove_push_subscriptions,
    save_push_subscription,
    set_reminder_enabled,
    unread_notification_count,
)
from app.services.storage_service import get_analysis_record

router = APIRouter(tags=["Reminders & Notifications"])


class ReminderToggleRequest(BaseModel):
    enabled: bool


class MedicineScheduleOverride(BaseModel):
    index: int
    times: list[str] | None = None
    duration_days: int | None = None


class CreateFromAnalysisRequest(BaseModel):
    timezone: str = "UTC"
    medicines: list[MedicineScheduleOverride] = []
    confirmed: bool = False


@router.get("/api/reminders", response_model=list[ReminderResponse])
async def get_reminders(
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[ReminderResponse]:
    return list_reminders(user.user_id)


@router.post("/api/reminders", response_model=list[ReminderResponse])
@limiter.limit("30/minute")
async def add_reminder(
    request: Request,
    body: ReminderCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[ReminderResponse]:
    try:
        return create_reminders(user.user_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/api/reminders/from-analysis/{analysis_id}", response_model=list[ReminderResponse])
@limiter.limit("30/minute")
async def create_reminders_from_analysis(
    request: Request,
    analysis_id: str,
    body: CreateFromAnalysisRequest | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[ReminderResponse]:
    record = get_analysis_record(analysis_id, user.user_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found.")

    if not body or not body.confirmed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Confirm every medicine schedule against the original prescription before creating reminders.",
        )
    tz = body.timezone
    overrides = {item.index: item for item in (body.medicines if body else [])}
    created: list[ReminderResponse] = []
    try:
        for idx, med in enumerate(record.medicines):
            # Never auto-schedule uncertain, unreadable, SOS/as-needed or
            # unnamed medicines — those need manual user-confirmed entry.
            schedule = getattr(med, "schedule", None) or {}
            if (
                getattr(med, "uncertain", False)
                or getattr(med, "agreement", "") in ("mismatch", "unreadable")
                or not (getattr(med, "name", None) or "").strip()
                or bool(schedule.get("as_needed"))
            ):
                continue
            ov = overrides.get(idx)
            created.extend(
                create_reminders_from_schedule(
                    user_id=user.user_id,
                    analysis_id=analysis_id,
                    medicine=med,
                    timezone_name=tz,
                    override_times=ov.times if ov else None,
                    override_duration_days=ov.duration_days if ov else None,
                )
            )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return created


@router.patch("/api/reminders/{reminder_id}", response_model=ReminderResponse)
async def toggle_reminder(
    reminder_id: str,
    body: ReminderToggleRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ReminderResponse:
    try:
        updated = set_reminder_enabled(user.user_id, reminder_id, body.enabled)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Reminder not found.")
    reminder = next((item for item in list_reminders(user.user_id) if item.id == reminder_id), None)
    if reminder is None:
        raise HTTPException(status_code=404, detail="Reminder not found.")
    return reminder


@router.delete("/api/reminders/{reminder_id}")
async def remove_reminder(
    reminder_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, bool]:
    if not delete_reminder(user.user_id, reminder_id):
        raise HTTPException(status_code=404, detail="Reminder not found.")
    return {"deleted": True}


@router.get("/api/notifications")
async def get_notifications(
    category: NotificationCategory | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return {
        "items": list_notifications(user.user_id, category=category),
        "unread_count": unread_notification_count(user.user_id),
    }


@router.post("/api/notifications/read-all")
async def read_all_notifications(
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, int]:
    return {"updated": mark_notification_read(user.user_id)}


@router.post("/api/notifications/{notification_id}/read")
async def read_notification(
    notification_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, int]:
    updated = mark_notification_read(user.user_id, notification_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Unread notification not found.")
    return {"updated": updated}


@router.delete("/api/notifications/{notification_id}")
async def remove_notification(
    notification_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, bool]:
    if not delete_notification(user.user_id, notification_id):
        raise HTTPException(status_code=404, detail="Notification not found.")
    return {"deleted": True}


@router.get("/api/push/config", response_model=PushConfigResponse)
async def get_push_config(
    settings: Settings = Depends(get_settings),
) -> PushConfigResponse:
    enabled = bool(
        settings.vapid_public_key
        and settings.vapid_private_key
        and settings.push_subscription_encryption_key
    )
    return PushConfigResponse(
        enabled=enabled,
        public_key=settings.vapid_public_key if enabled else None,
    )


@router.post("/api/push/subscriptions")
@limiter.limit("10/minute")
async def add_push_subscription(
    request: Request,
    body: PushSubscriptionRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    if not (
        settings.vapid_public_key
        and settings.vapid_private_key
        and settings.push_subscription_encryption_key
    ):
        raise HTTPException(
            status_code=503,
            detail="Web Push is not configured. Set the server-side VAPID keys and subscription encryption key.",
        )
    try:
        save_push_subscription(user.user_id, body.subscription, settings)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"subscribed": True}


@router.delete("/api/push/subscriptions")
async def remove_all_push_subscriptions(
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, int]:
    return {"removed": remove_push_subscriptions(user.user_id)}
