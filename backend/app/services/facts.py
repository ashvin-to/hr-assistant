"""Deterministic factual rendering from validated DB DTOs.

Every employee-specific sentence the system can produce is built here, in
plain Python, from DTO fields that came from database rows. No LLM is
involved in generating numbers, dates, or statuses — The chat layer may *phrase*
around these facts, but the facts themselves originate here (and widgets
are rendered from the same DTOs), so core data never depends on model output.
"""

from app.models import Employee, LeaveBalance, LeavePolicy, LeaveRequest, LeaveType
from app.schemas import (
    EmployeeProfileDTO,
    LeaveBalanceDTO,
    LeaveBalanceItemDTO,
    LeaveHistoryDTO,
    LeaveHistoryItemDTO,
)


def to_profile_dto(employee: Employee) -> EmployeeProfileDTO:
    return EmployeeProfileDTO(
        employee_code=employee.employee_code,
        full_name=employee.full_name,
        department=employee.department,
        designation=employee.designation,
        manager_name=employee.manager.full_name if employee.manager is not None else None,
        joining_date=employee.joining_date,
        work_location=employee.work_location,
    )


def balance_item(balance: LeaveBalance, leave_type: LeaveType) -> LeaveBalanceItemDTO:
    return LeaveBalanceItemDTO(
        leave_type_code=leave_type.code,
        leave_type_name=leave_type.name,
        leave_year=balance.leave_year,
        annual_quota_days=balance.annual_quota_days,
        used_days=balance.used_days,
        remaining_days=balance.annual_quota_days - balance.used_days,
    )


def to_balance_dto(rows: list[tuple[LeaveBalance, LeaveType]], leave_year: int) -> LeaveBalanceDTO:
    items = [balance_item(balance, leave_type) for balance, leave_type in rows]
    return LeaveBalanceDTO(
        leave_year=leave_year,
        items=items,
        total_remaining_days=sum(item.remaining_days for item in items),
        record_count=len(items),
    )


def to_history_dto(rows: list[tuple[LeaveRequest, LeaveType]]) -> LeaveHistoryDTO:
    return LeaveHistoryDTO(
        items=[
            LeaveHistoryItemDTO(
                leave_type_code=leave_type.code,
                leave_type_name=leave_type.name,
                start_date=request.start_date,
                end_date=request.end_date,
                days=request.days,
                status=request.status,
            )
            for request, leave_type in rows
        ]
    )


# --- deterministic text (facts only; wording contains no invented data) ----

def profile_text(dto: EmployeeProfileDTO) -> str:
    manager = dto.manager_name or "None recorded"
    return (
        f"{dto.full_name} ({dto.employee_code}) — {dto.designation}, {dto.department}. "
        f"Manager: {manager}. Joined {dto.joining_date.isoformat()}. "
        f"Work location: {dto.work_location}."
    )


def balance_summary_text(dto: LeaveBalanceDTO) -> str:
    if dto.record_count == 0:
        return f"No leave balance records are recorded for {dto.leave_year}."
    parts = ", ".join(
        f"{item.leave_type_name}: {item.remaining_days} remaining "
        f"({item.used_days} used of {item.annual_quota_days})"
        for item in dto.items
    )
    return (
        f"Your {dto.leave_year} leave balances — {parts}. "
        f"Total remaining: {dto.total_remaining_days} days."
    )


def balance_not_found_text(requested_code: str, dto: LeaveBalanceDTO) -> str:
    """Missing-record response. Distinct from a real remaining balance of 0,
    which is always reported through balance_summary_text instead."""
    known = ", ".join(item.leave_type_name for item in dto.items) or "none"
    return (
        f"You have no {requested_code} leave balance record for {dto.leave_year}. "
        f"Your recorded leave types are: {known}."
    )


def history_text(dto: LeaveHistoryDTO) -> str:
    if not dto.items:
        return "You have no recorded leave requests."
    parts = "; ".join(
        f"{item.leave_type_name} {item.start_date.isoformat()} to {item.end_date.isoformat()} "
        f"({item.days} days, {item.status})"
        for item in dto.items
    )
    return f"Your latest leave requests — {parts}."


def policy_unavailable_text() -> str:
    return (
        "That information is not in the leave policy I can access. "
        "Please contact HR for assistance."
    )


def policy_text(policy: LeavePolicy) -> str:
    return policy.content
