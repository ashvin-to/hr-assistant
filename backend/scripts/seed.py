"""Reproducible seed data: 9 fictional employees, balances, history, demo policies.

All people, balances, and policies are fictional. Policy rows are explicitly
labelled demonstration text, not official employment regulations.

Run against a freshly migrated database:
    uv run python scripts/reset_db.py   (recommended: drop + migrate + seed)
    uv run python scripts/seed.py       (seed only; no-op if already seeded)
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db import build_engine  # noqa: E402
from app.models import Employee, LeaveBalance, LeavePolicy, LeaveRequest, LeaveType  # noqa: E402
from app.security import hash_password  # noqa: E402

DEMO_PASSWORD = "demo-password-2026"
LEAVE_YEAR = 2026

DEMO_POLICY_NOTICE = (
    "Demonstration policy for the Acme Software HR assistant prototype. "
    "This is fictional example text, not an official Acme Software employment regulation. "
)

# (employee_code, email, full_name, department, designation, manager_code, joining_date, location)
EMPLOYEES: list[tuple[str, str, str, str, str, str | None, date, str]] = [
    ("ACM-001", "aarav.mehta@acme.example", "Aarav Mehta", "Engineering", "Engineering Manager", None, date(2019, 6, 3), "Bengaluru"),
    ("ACM-002", "priya.sharma@acme.example", "Priya Sharma", "Engineering", "Senior Software Engineer", "ACM-001", date(2021, 1, 11), "Bengaluru"),
    ("ACM-003", "rohan.verma@acme.example", "Rohan Verma", "Engineering", "Software Engineer", "ACM-001", date(2022, 7, 18), "Pune"),
    ("ACM-004", "sneha.iyer@acme.example", "Sneha Iyer", "Design", "Product Designer", "ACM-001", date(2020, 9, 14), "Remote"),
    ("ACM-005", "kabir.singh@acme.example", "Kabir Singh", "Support", "Customer Support Specialist", "ACM-001", date(2023, 2, 6), "Delhi"),
    ("ACM-006", "ananya.rao@acme.example", "Ananya Rao", "Human Resources", "HR Manager", "ACM-001", date(2020, 3, 2), "Mumbai"),
    ("ACM-007", "vikram.nair@acme.example", "Vikram Nair", "Engineering", "Staff Engineer", "ACM-001", date(2018, 11, 5), "Remote"),
    ("ACM-008", "meera.joshi@acme.example", "Meera Joshi", "Data", "Data Analyst", "ACM-001", date(2026, 10, 26), "Hyderabad"),
    ("ACM-009", "arjun.patel@acme.example", "Arjun Patel", "Engineering", "Software Engineer", "ACM-001", date(2025, 2, 17), "Chennai"),
]

# (code, name, default quota, description)
LEAVE_TYPES: list[tuple[str, str, int, str]] = [
    ("ANNUAL", "Annual Leave", 20, "Planned vacation and personal time off."),
    ("SICK", "Sick Leave", 12, "Leave for illness or medical appointments."),
    ("CASUAL", "Casual Leave", 8, "Short-notice personal leave."),
    ("MATERNITY", "Maternity / Parental Leave", 90, "Parental leave for new parents."),
    ("UNPAID", "Unpaid Leave", 30, "Unpaid leave, by prior agreement."),
]

# employee_code -> list of (leave_type_code, annual_quota_days, used_days)
# Edge cases: Sneha has used == quota (zero remaining, but a real record);
# Arjun has no SICK/CASUAL records at all (missing != zero); Meera is new
# with full quotas and no history (see LEAVE_REQUESTS: no ACM-008 rows).
BALANCES: dict[str, list[tuple[str, int, int]]] = {
    "ACM-001": [("ANNUAL", 20, 5), ("SICK", 12, 1), ("CASUAL", 8, 2)],
    "ACM-002": [("ANNUAL", 20, 8), ("SICK", 12, 3), ("CASUAL", 8, 1)],
    "ACM-003": [("ANNUAL", 20, 4), ("SICK", 12, 0), ("CASUAL", 8, 2)],
    "ACM-004": [("ANNUAL", 20, 20), ("SICK", 12, 2)],
    "ACM-005": [("ANNUAL", 20, 3), ("SICK", 12, 5), ("CASUAL", 8, 0)],
    "ACM-006": [("ANNUAL", 20, 6), ("SICK", 12, 0), ("CASUAL", 8, 8)],
    "ACM-007": [("ANNUAL", 20, 11), ("SICK", 12, 4), ("CASUAL", 8, 3), ("UNPAID", 30, 0)],
    "ACM-008": [("ANNUAL", 20, 0), ("SICK", 12, 0), ("CASUAL", 8, 0)],
    "ACM-009": [("ANNUAL", 20, 1)],
}

# (employee_code, leave_type_code, start, end, status); days computed inclusive.
LEAVE_REQUESTS: list[tuple[str, str, date, date, str]] = [
    # Aarav (manager)
    ("ACM-001", "ANNUAL", date(2026, 3, 9), date(2026, 3, 13), "APPROVED"),
    ("ACM-001", "CASUAL", date(2026, 8, 21), date(2026, 8, 21), "APPROVED"),
    # Priya — multiple types, one rejected
    ("ACM-002", "ANNUAL", date(2025, 12, 22), date(2025, 12, 26), "APPROVED"),
    ("ACM-002", "SICK", date(2026, 2, 11), date(2026, 2, 12), "APPROVED"),
    ("ACM-002", "ANNUAL", date(2026, 6, 15), date(2026, 6, 19), "APPROVED"),
    ("ACM-002", "CASUAL", date(2026, 9, 4), date(2026, 9, 4), "REJECTED"),
    # Rohan — pending request
    ("ACM-003", "ANNUAL", date(2026, 5, 4), date(2026, 5, 5), "APPROVED"),
    ("ACM-003", "ANNUAL", date(2026, 12, 21), date(2026, 12, 23), "PENDING"),
    # Sneha — used all annual days
    ("ACM-004", "ANNUAL", date(2026, 1, 12), date(2026, 1, 16), "APPROVED"),
    ("ACM-004", "ANNUAL", date(2026, 4, 6), date(2026, 4, 10), "APPROVED"),
    ("ACM-004", "ANNUAL", date(2026, 7, 20), date(2026, 7, 31), "APPROVED"),
    ("ACM-004", "SICK", date(2026, 10, 5), date(2026, 10, 6), "APPROVED"),
    # Kabir
    ("ACM-005", "SICK", date(2026, 3, 2), date(2026, 3, 4), "APPROVED"),
    ("ACM-005", "ANNUAL", date(2026, 8, 10), date(2026, 8, 12), "APPROVED"),
    # Ananya
    ("ACM-006", "ANNUAL", date(2026, 2, 23), date(2026, 2, 27), "APPROVED"),
    ("ACM-006", "CASUAL", date(2026, 11, 13), date(2026, 11, 13), "CANCELLED"),
    # Vikram — long history (11 rows) to exercise latest-N limiting
    ("ACM-007", "ANNUAL", date(2025, 1, 6), date(2025, 1, 8), "APPROVED"),
    ("ACM-007", "SICK", date(2025, 3, 17), date(2025, 3, 18), "APPROVED"),
    ("ACM-007", "ANNUAL", date(2025, 5, 12), date(2025, 5, 16), "APPROVED"),
    ("ACM-007", "CASUAL", date(2025, 8, 14), date(2025, 8, 14), "APPROVED"),
    ("ACM-007", "ANNUAL", date(2025, 10, 20), date(2025, 10, 24), "APPROVED"),
    ("ACM-007", "SICK", date(2026, 1, 19), date(2026, 1, 20), "APPROVED"),
    ("ACM-007", "ANNUAL", date(2026, 3, 30), date(2026, 4, 3), "APPROVED"),
    ("ACM-007", "CASUAL", date(2026, 6, 8), date(2026, 6, 8), "APPROVED"),
    ("ACM-007", "ANNUAL", date(2026, 7, 13), date(2026, 7, 17), "APPROVED"),
    ("ACM-007", "CASUAL", date(2026, 9, 25), date(2026, 9, 25), "APPROVED"),
    ("ACM-007", "ANNUAL", date(2026, 11, 16), date(2026, 11, 20), "APPROVED"),
    # Meera (ACM-008): intentionally no rows — new joiner, no history.
    # Arjun
    ("ACM-009", "ANNUAL", date(2026, 6, 1), date(2026, 6, 1), "APPROVED"),
]

# (code, title, body_after_notice, keywords)
POLICIES: list[tuple[str, str, str, str]] = [
    ("annual_leave_entitlement", "[DEMO POLICY] Annual Leave Entitlement",
     "Employees are entitled to 20 days of annual leave per leave year. Annual leave must normally be booked at least 10 working days in advance and approved by your manager.",
     "annual vacation holiday entitled days per year"),
    ("sick_leave", "[DEMO POLICY] Sick Leave",
     "Employees may take up to 12 days of sick leave per leave year for illness or medical appointments. For absences of 3 or more consecutive days, a medical certificate may be requested.",
     "sick medical illness doctor certificate hospital"),
    ("casual_leave", "[DEMO POLICY] Casual Leave",
     "Employees may take up to 8 days of casual leave per leave year for short-notice personal needs. Casual leave is normally taken in single-day increments where possible.",
     "casual short notice personal errand single day"),
    ("leave_carry_forward", "[DEMO POLICY] Leave Carry Forward",
     "Up to 5 unused annual leave days may be carried forward into the next leave year, if approved by your manager before the year-end deadline. Carried-forward days expire at the end of June.",
     "carry forward rollover unused expire next year"),
    ("maternity_and_parental_leave", "[DEMO POLICY] Maternity and Parental Leave",
     "New parents may take up to 90 days of maternity or parental leave per child. Employees should notify HR at least 4 weeks before the expected start date where practicable.",
     "maternity paternity parental baby child birth newborn"),
    ("unpaid_leave", "[DEMO POLICY] Unpaid Leave",
     "Unpaid leave of up to 30 days per leave year may be granted, subject to prior manager and HR approval. Unpaid leave does not count against paid leave balances.",
     "unpaid without pay loss of pay lwp extension no pay"),
    ("probation_new_joiner_leave", "[DEMO POLICY] Leave During Probation",
     "During the first 90 days of employment (probation), employees may take sick leave immediately, and annual leave subject to manager approval. Casual leave begins after probation.",
     "probation new joiner joining first 90 days newcomer"),
    ("applying_for_leave", "[DEMO POLICY] Applying for Leave and Approvals",
     "To apply for leave, submit your dates to your manager through the normal internal process and wait for approval before travelling. This assistant can only show your balances and history; it cannot submit leave requests.",
     "apply application approve approval submit book request process manager"),
    ("weekends_and_holidays", "[DEMO POLICY] Weekends and Public Holidays",
     "Saturdays, Sundays, and company public holidays do not count against your leave balance. Leave days are counted in working days.",
     "weekend public holiday holidays saturday sunday working days counted"),
    ("cancelling_or_extending_leave", "[DEMO POLICY] Cancelling or Extending Leave",
     "If you need to cancel or extend approved leave, contact your manager and HR as soon as possible. Extensions are treated as a new request and must not exceed your remaining balance.",
     "cancel extension extend change modify postpone reschedule"),
]


def seed_database(db: Session, demo_password: str = DEMO_PASSWORD, *, unique_hash_per_employee: bool = True) -> bool:
    """Seed all tables in one transaction. Returns False if already seeded."""
    if db.scalar(select(Employee.id).limit(1)) is not None:
        return False

    shared_hash = None if unique_hash_per_employee else hash_password(demo_password)

    employees: dict[str, Employee] = {}
    for code, email, full_name, department, designation, _mgr, joining, location in EMPLOYEES:
        employee = Employee(
            employee_code=code,
            email=email,
            password_hash=shared_hash or hash_password(demo_password),
            full_name=full_name,
            department=department,
            designation=designation,
            joining_date=joining,
            work_location=location,
            is_active=True,
        )
        employees[code] = employee
        db.add(employee)
    db.flush()
    for code, _email, _name, _dept, _desig, manager_code, _joining, _loc in EMPLOYEES:
        if manager_code is not None:
            employees[code].manager_id = employees[manager_code].id
    db.flush()

    leave_types: dict[str, LeaveType] = {}
    for code, name, quota, description in LEAVE_TYPES:
        leave_type = LeaveType(code=code, name=name, default_annual_quota_days=quota, description=description)
        leave_types[code] = leave_type
        db.add(leave_type)
    db.flush()

    for employee_code, rows in BALANCES.items():
        for type_code, quota, used in rows:
            db.add(LeaveBalance(
                employee_id=employees[employee_code].id,
                leave_type_id=leave_types[type_code].id,
                leave_year=LEAVE_YEAR,
                annual_quota_days=quota,
                used_days=used,
            ))

    for employee_code, type_code, start, end, status in LEAVE_REQUESTS:
        db.add(LeaveRequest(
            employee_id=employees[employee_code].id,
            leave_type_id=leave_types[type_code].id,
            start_date=start,
            end_date=end,
            days=(end - start).days + 1,
            status=status,
        ))

    for code, title, body, keywords in POLICIES:
        db.add(LeavePolicy(
            code=code,
            title=title,
            content=DEMO_POLICY_NOTICE + body,
            keywords=keywords,
            effective_date=date(2026, 1, 1),
            version=1,
            is_active=True,
        ))

    db.commit()
    return True


def main() -> int:
    import os

    url = os.environ.get("DATABASE_URL") or f"sqlite:///{Path(__file__).resolve().parents[1] / 'acme_hr.db'}"
    if url.startswith("sqlite:///./"):
        url = f"sqlite:///{Path(__file__).resolve().parents[1] / url[len('sqlite:///./'):]}"
    engine = build_engine(url)
    with Session(engine) as db:
        created = seed_database(db)
    print("Seed complete." if created else "Database already seeded; nothing to do.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
