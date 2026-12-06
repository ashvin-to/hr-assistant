"""ALL database queries live here.

Session-scoping rule: every employee-data function takes ``employee_id``
obtained server-side from the authenticated session (see security.py) and
filters by it in the query itself. No function accepts a target employee
from a request body, URL, or model output — by construction.
All queries are parameterized ORM statements; no string SQL anywhere.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Employee, LeaveBalance, LeavePolicy, LeaveRequest, LeaveType

CURRENT_LEAVE_YEAR = 2026

# Friendly aliases normalised server-side to canonical leave-type codes.
LEAVE_TYPE_ALIASES: dict[str, str] = {
    "ANNUAL": "ANNUAL",
    "ANNUAL LEAVE": "ANNUAL",
    "VACATION": "ANNUAL",
    "HOLIDAY": "ANNUAL",
    "SICK": "SICK",
    "SICK LEAVE": "SICK",
    "MEDICAL": "SICK",
    "MEDICAL LEAVE": "SICK",
    "CASUAL": "CASUAL",
    "CASUAL LEAVE": "CASUAL",
    "MATERNITY": "MATERNITY",
    "MATERNITY LEAVE": "MATERNITY",
    "PATERNITY": "MATERNITY",
    "PARENTAL": "MATERNITY",
    "PARENTAL LEAVE": "MATERNITY",
    "UNPAID": "UNPAID",
    "UNPAID LEAVE": "UNPAID",
    "LOSS OF PAY": "UNPAID",
    "LOP": "UNPAID",
}


def normalise_leave_type_code(raw: str) -> str:
    """Upper-case/trim and map known aliases; unknown input stays unknown
    (upper-cased) so callers can return an explicit not-found — never a guess."""
    key = " ".join(raw.strip().upper().split())
    return LEAVE_TYPE_ALIASES.get(key, key)


# --- identity (auth only; not employee-data access) ------------------------

def get_employee_by_email(db: Session, email: str) -> Employee | None:
    return db.scalar(select(Employee).where(Employee.email == email.strip().lower()))


def get_employee_by_id(db: Session, employee_id: int) -> Employee | None:
    return db.get(Employee, employee_id)


# --- session-scoped employee data ------------------------------------------

def get_my_profile(db: Session, employee_id: int) -> Employee | None:
    """Return the session employee with manager eagerly loaded."""
    stmt = (
        select(Employee)
        .where(Employee.id == employee_id)
        .options(selectinload(Employee.manager))
    )
    return db.scalar(stmt)


def get_my_leave_balances(
    db: Session, employee_id: int, leave_year: int = CURRENT_LEAVE_YEAR
) -> list[tuple[LeaveBalance, LeaveType]]:
    """All balance records for the session employee/year (existing records only)."""
    stmt = (
        select(LeaveBalance, LeaveType)
        .join(LeaveType, LeaveType.id == LeaveBalance.leave_type_id)
        .where(
            LeaveBalance.employee_id == employee_id,
            LeaveBalance.leave_year == leave_year,
        )
        .order_by(LeaveType.code)
    )
    return [(balance, leave_type) for balance, leave_type in db.execute(stmt).all()]


def get_my_leave_balance_for_type(
    db: Session, employee_id: int, leave_type_code: str, leave_year: int = CURRENT_LEAVE_YEAR
) -> tuple[LeaveBalance, LeaveType] | None:
    """One balance record, or None if no record exists for that type.

    None (missing record) is intentionally distinct from a record whose
    remaining balance is 0 — callers must not conflate the two.
    """
    code = normalise_leave_type_code(leave_type_code)
    stmt = (
        select(LeaveBalance, LeaveType)
        .join(LeaveType, LeaveType.id == LeaveBalance.leave_type_id)
        .where(
            LeaveBalance.employee_id == employee_id,
            LeaveBalance.leave_year == leave_year,
            LeaveType.code == code,
        )
    )
    row = db.execute(stmt).first()
    return (row[0], row[1]) if row is not None else None


def get_my_leave_history(
    db: Session, employee_id: int, limit: int = 5
) -> list[tuple[LeaveRequest, LeaveType]]:
    """Latest leave requests for the session employee, newest first."""
    if not 1 <= limit <= 10:
        raise ValueError("limit must be between 1 and 10")
    stmt = (
        select(LeaveRequest, LeaveType)
        .join(LeaveType, LeaveType.id == LeaveRequest.leave_type_id)
        .where(LeaveRequest.employee_id == employee_id)
        .order_by(LeaveRequest.start_date.desc(), LeaveRequest.id.desc())
        .limit(limit)
    )
    return [(request, leave_type) for request, leave_type in db.execute(stmt).all()]


# --- policy data (company-wide, non-personal) ------------------------------

def list_active_policies(db: Session) -> list[LeavePolicy]:
    stmt = select(LeavePolicy).where(LeavePolicy.is_active.is_(True)).order_by(LeavePolicy.code)
    return list(db.scalars(stmt).all())


def get_policy_by_code(db: Session, code: str) -> LeavePolicy | None:
    stmt = select(LeavePolicy).where(
        LeavePolicy.code == code, LeavePolicy.is_active.is_(True)
    )
    return db.scalar(stmt)
