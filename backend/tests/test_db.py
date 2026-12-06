"""Database behaviour: constraints, FK enforcement, session-scoped repositories."""

from datetime import date

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app import repositories
from app.models import Employee, LeaveBalance, LeavePolicy, LeaveRequest
from app.services import facts


def _employee(db, email: str) -> Employee:
    employee = repositories.get_employee_by_email(db, email)
    assert employee is not None
    return employee


def test_foreign_keys_enforced_on_connection(db):
    assert db.scalar(text("PRAGMA foreign_keys")) == 1


def test_foreign_key_violation_rejected(db):
    priya = _employee(db, "priya.sharma@acme.example")
    db.add(LeaveBalance(employee_id=priya.id, leave_type_id=999999, leave_year=2026,
                        annual_quota_days=20, used_days=0))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_balance_check_used_cannot_exceed_quota(db):
    priya = _employee(db, "priya.sharma@acme.example")
    some_type_id = db.scalar(select(LeaveBalance.leave_type_id).where(LeaveBalance.employee_id != priya.id).limit(1))
    db.add(LeaveBalance(employee_id=priya.id, leave_type_id=some_type_id, leave_year=2099,
                        annual_quota_days=5, used_days=6))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_leave_request_checks(db):
    priya = _employee(db, "priya.sharma@acme.example")
    type_id = db.scalar(select(LeaveBalance.leave_type_id).where(LeaveBalance.employee_id == priya.id).limit(1))
    db.add(LeaveRequest(employee_id=priya.id, leave_type_id=type_id,
                        start_date=date(2026, 5, 10), end_date=date(2026, 5, 9),
                        days=1, status="PENDING"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    db.add(LeaveRequest(employee_id=priya.id, leave_type_id=type_id,
                        start_date=date(2026, 5, 9), end_date=date(2026, 5, 10),
                        days=2, status="MAYBE"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_unique_constraints(db):
    priya = _employee(db, "priya.sharma@acme.example")
    duplicate = Employee(employee_code="ACM-002", email="other@acme.example", password_hash="x",
                         full_name="Dup", department="X", designation="Y",
                         joining_date=date(2024, 1, 1), work_location="Z")
    db.add(duplicate)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    assert priya.employee_code == "ACM-002"


def test_profile_repository_includes_manager(db):
    priya = _employee(db, "priya.sharma@acme.example")
    profile = repositories.get_my_profile(db, priya.id)
    assert profile is not None
    dto = facts.to_profile_dto(profile)
    assert dto.full_name == "Priya Sharma"
    assert dto.manager_name == "Aarav Mehta"
    assert dto.department == "Engineering"


def test_balance_remaining_computed_and_zero_is_a_real_record(db):
    sneha = _employee(db, "sneha.iyer@acme.example")
    row = repositories.get_my_leave_balance_for_type(db, sneha.id, "annual")
    assert row is not None  # a record EXISTS ...
    item = facts.balance_item(row[0], row[1])
    assert item.remaining_days == 0  # ... whose remaining is genuinely zero
    assert item.annual_quota_days == 20 and item.used_days == 20


def test_missing_balance_record_is_distinct_from_zero(db):
    arjun = _employee(db, "arjun.patel@acme.example")
    # No SICK/CASUAL records for Arjun: None (missing), never 0.
    assert repositories.get_my_leave_balance_for_type(db, arjun.id, "SICK") is None
    assert repositories.get_my_leave_balance_for_type(db, arjun.id, "medical") is None
    dto = facts.to_balance_dto(repositories.get_my_leave_balances(db, arjun.id), 2026)
    assert dto.record_count == 1
    assert [item.leave_type_code for item in dto.items] == ["ANNUAL"]


def test_leave_type_alias_and_unknown(db):
    priya = _employee(db, "priya.sharma@acme.example")
    assert repositories.get_my_leave_balance_for_type(db, priya.id, "medical leave") is not None
    assert repositories.get_my_leave_balance_for_type(db, priya.id, "space tourism") is None


def test_balance_summary_total(db):
    priya = _employee(db, "priya.sharma@acme.example")
    dto = facts.to_balance_dto(repositories.get_my_leave_balances(db, priya.id), 2026)
    assert dto.total_remaining_days == sum(i.remaining_days for i in dto.items)
    assert dto.record_count == 3


def test_history_latest_first_and_limit(db):
    vikram = _employee(db, "vikram.nair@acme.example")
    latest5 = repositories.get_my_leave_history(db, vikram.id, limit=5)
    assert len(latest5) == 5
    assert latest5[0][0].start_date == date(2026, 11, 16)
    assert len(repositories.get_my_leave_history(db, vikram.id, limit=10)) == 10
    with pytest.raises(ValueError):
        repositories.get_my_leave_history(db, vikram.id, limit=0)


def test_new_employee_has_no_history(db):
    meera = _employee(db, "meera.joshi@acme.example")
    assert repositories.get_my_leave_history(db, meera.id) == []


def test_repositories_are_scoped_to_session_employee(db):
    priya = _employee(db, "priya.sharma@acme.example")
    sneha = _employee(db, "sneha.iyer@acme.example")
    priya_history = repositories.get_my_leave_history(db, priya.id, limit=10)
    assert all(req.employee_id == priya.id for req, _ in priya_history)
    assert repositories.get_my_profile(db, priya.id).id != sneha.id  # sanity: distinct people


def test_seed_counts_and_edge_cases(db):
    assert db.scalar(select(func.count()).select_from(Employee)) == 9
    assert db.scalar(select(func.count()).select_from(LeavePolicy)) == 10
    # Manager with direct reports
    aarav = _employee(db, "aarav.mehta@acme.example")
    assert len(aarav.direct_reports) >= 2
    # Pending request exists (Rohan)
    rohan = _employee(db, "rohan.verma@acme.example")
    statuses = [r.status for r, _ in repositories.get_my_leave_history(db, rohan.id, limit=10)]
    assert "PENDING" in statuses
    # Policies clearly labelled demonstration content
    for policy in db.scalars(select(LeavePolicy)).all():
        assert "not an official" in policy.content
        assert policy.title.startswith("[DEMO POLICY]")


def test_passwords_stored_as_argon2id_hashes(db):
    employee = _employee(db, "priya.sharma@acme.example")
    assert employee.password_hash.startswith("$argon2id$")
    assert "demo-password" not in employee.password_hash
