"""Pydantic DTOs crossing the API boundary.

Security-relevant choices:
- ``extra="forbid"`` everywhere: a client cannot smuggle an ``employee_id``
  (or any other field) into a request. There is intentionally no employee-id
  field on any request schema.
- Response DTOs expose only display fields — never ``password_hash``,
  internal ids other than the caller's own, or ``is_active``.
- ``remaining_days`` is computed from validated DB values in the service layer.
"""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.intent import Intent


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginRequest(_StrictModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _normalise_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("invalid email")
        return value


class EmployeeProfileDTO(_StrictModel):
    employee_code: str
    full_name: str
    department: str
    designation: str
    manager_name: str | None
    joining_date: date
    work_location: str


class LeaveBalanceItemDTO(_StrictModel):
    leave_type_code: str
    leave_type_name: str
    leave_year: int
    annual_quota_days: int
    used_days: int
    remaining_days: int


class LeaveBalanceDTO(_StrictModel):
    """Balances for one employee/year.

    ``items`` contains only types for which a DB record exists. An employee
    with no records at all has ``items == []`` and ``record_count == 0`` —
    distinguishable from a real record whose remaining balance is 0.
    """

    leave_year: int
    items: list[LeaveBalanceItemDTO]
    total_remaining_days: int
    record_count: int


class LeaveHistoryItemDTO(_StrictModel):
    leave_type_code: str
    leave_type_name: str
    start_date: date
    end_date: date
    days: int
    status: str


class LeaveHistoryDTO(_StrictModel):
    items: list[LeaveHistoryItemDTO]


class HealthResponse(_StrictModel):
    status: str


# --- Chat DTOs ------------------------------------------------------

MAX_MESSAGE_LENGTH = 500


class ChatRequest(_StrictModel):
    """Chat input. Strict: any extra field (e.g. a forged employee_id) → 422."""

    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)

    @field_validator("message")
    @classmethod
    def _non_empty_when_stripped(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must not be empty")
        return value.strip()


class WidgetType(StrEnum):
    PROFILE = "PROFILE"
    LEAVE_BALANCE = "LEAVE_BALANCE"
    LEAVE_HISTORY = "LEAVE_HISTORY"
    NONE = "NONE"


class ChatResponse(_StrictModel):
    """Structured chat response with a discriminated widget payload.

    The validator guarantees widget_payload's type matches widget_type, and
    NONE always carries null. Arbitrary HTML/frontend instructions cannot be
    represented in this schema at all.
    """

    request_id: str
    success: bool
    intent: Intent
    message: str
    widget_type: WidgetType
    widget_payload: EmployeeProfileDTO | LeaveBalanceDTO | LeaveHistoryDTO | None = None

    @model_validator(mode="after")
    def _widget_matches_type(self) -> "ChatResponse":
        payload = self.widget_payload
        expected = {
            WidgetType.PROFILE: EmployeeProfileDTO,
            WidgetType.LEAVE_BALANCE: LeaveBalanceDTO,
            WidgetType.LEAVE_HISTORY: LeaveHistoryDTO,
            WidgetType.NONE: type(None),
        }[self.widget_type]
        if expected is type(None):
            if payload is not None:
                raise ValueError("widget_type NONE requires a null widget_payload")
        elif not isinstance(payload, expected):
            raise ValueError(f"widget_type {self.widget_type.value} requires a {expected.__name__} payload")
        return self
