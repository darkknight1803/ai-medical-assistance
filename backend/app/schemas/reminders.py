"""Request and response models for reminders, notifications, and Web Push."""

from datetime import date, datetime
import re
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator

ReminderCategory = Literal["medicine", "appointment", "medical_test", "follow_up"]
ReminderRepeat = Literal["once", "daily", "weekly", "custom"]
NotificationCategory = Literal[
    "medicine",
    "appointment",
    "medical_test",
    "follow_up",
    "analysis",
]


class ReminderCreateRequest(BaseModel):
    """A user-confirmed one-time or repeating medical reminder."""

    category: ReminderCategory
    title: str = Field(min_length=1, max_length=180)
    details: dict[str, Any] = Field(default_factory=dict)
    analysis_id: str | None = Field(default=None, max_length=80)
    scheduled_at: datetime | None = None
    times: list[str] = Field(default_factory=list, max_length=8)
    repeat: ReminderRepeat = "once"
    selected_days: list[int] = Field(default_factory=list, max_length=7)
    start_date: date | None = None
    end_date: date | None = None
    timezone: str = "UTC"
    lead_minutes: int = Field(default=0, ge=0, le=10080)
    confirmed: bool = False

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("A valid IANA timezone is required.") from exc
        return value

    @field_validator("times")
    @classmethod
    def validate_times(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("Reminder times must be unique.")
        for value in values:
            if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
                raise ValueError("Times must use 24-hour HH:MM format.")
        return values

    @field_validator("selected_days")
    @classmethod
    def validate_days(cls, values: list[int]) -> list[int]:
        if any(day < 0 or day > 6 for day in values):
            raise ValueError("Selected weekdays must be numbers from 0 to 6.")
        return sorted(set(values))

    @model_validator(mode="after")
    def validate_schedule_shape(self):
        if not self.confirmed:
            raise ValueError("Confirm the reminder details before scheduling.")
        if not self.title.strip():
            raise ValueError("Reminder title cannot be blank.")
        if self.category == "medicine":
            if self.repeat == "once":
                raise ValueError("Medicine reminders must use a repeating schedule.")
            if not self.times:
                raise ValueError("Add at least one reminder time.")
            if not self.start_date or not self.end_date:
                raise ValueError("Medicine reminders need confirmed start and end dates.")
            if self.end_date < self.start_date:
                raise ValueError("End date cannot be before start date.")
            if self.repeat in ("weekly", "custom") and not self.selected_days:
                raise ValueError("Select at least one weekday for this schedule.")
        else:
            if self.repeat != "once" or self.scheduled_at is None:
                raise ValueError("Appointments, tests, and follow-ups require a one-time date and time.")
            if self.scheduled_at.tzinfo is None:
                raise ValueError("Scheduled date and time must include a timezone.")
        return self


class ReminderResponse(BaseModel):
    id: str
    category: ReminderCategory
    title: str
    details: dict[str, Any]
    analysis_id: str | None = None
    next_at: datetime | None = None
    repeat: ReminderRepeat
    timezone: str
    enabled: bool
    created_at: datetime


class NotificationResponse(BaseModel):
    id: str
    category: NotificationCategory
    title: str
    body: str
    reminder_id: str | None = None
    analysis_id: str | None = None
    created_at: datetime
    read_at: datetime | None = None


class PushSubscriptionRequest(BaseModel):
    subscription: dict[str, Any]


class PushConfigResponse(BaseModel):
    enabled: bool
    public_key: str | None = None
