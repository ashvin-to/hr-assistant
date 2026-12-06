"""Deterministic factual text is generated from DTOs only (no LLM involved)."""

from app import repositories
from app.services import facts


def _dto(db, email, kind):
    employee = repositories.get_employee_by_email(db, email)
    assert employee is not None
    if kind == "balance":
        return facts.to_balance_dto(repositories.get_my_leave_balances(db, employee.id), 2026)
    if kind == "history":
        return facts.to_history_dto(repositories.get_my_leave_history(db, employee.id, limit=5))
    return facts.to_profile_dto(repositories.get_my_profile(db, employee.id))


def test_profile_text_uses_dto_values(db):
    dto = _dto(db, "priya.sharma@acme.example", "profile")
    text = facts.profile_text(dto)
    assert "Priya Sharma" in text and "Aarav Mehta" in text and "Engineering" in text


def test_balance_text_reflects_exact_db_numbers(db):
    dto = _dto(db, "priya.sharma@acme.example", "balance")
    text = facts.balance_summary_text(dto)
    for item in dto.items:
        assert f"{item.remaining_days} remaining" in text
        assert f"{item.used_days} used of {item.annual_quota_days}" in text
    assert f"Total remaining: {dto.total_remaining_days} days" in text


def test_zero_balance_text_says_zero_not_missing(db):
    sneha = repositories.get_employee_by_email(db, "sneha.iyer@acme.example")
    row = repositories.get_my_leave_balance_for_type(db, sneha.id, "ANNUAL")
    dto = facts.to_balance_dto(repositories.get_my_leave_balances(db, sneha.id), 2026)
    text = facts.balance_summary_text(dto)
    assert "Annual Leave: 0 remaining (20 used of 20)" in text
    assert row is not None


def test_missing_balance_text_is_explicitly_not_found(db):
    dto = _dto(db, "arjun.patel@acme.example", "balance")
    text = facts.balance_not_found_text("SICK", dto)
    assert "no SICK leave balance record" in text
    assert "Annual Leave" in text  # lists what IS recorded


def test_empty_history_text(db):
    dto = _dto(db, "meera.joshi@acme.example", "history")
    assert facts.history_text(dto) == "You have no recorded leave requests."


def test_history_text_lists_status_and_dates(db):
    dto = _dto(db, "rohan.verma@acme.example", "history")
    text = facts.history_text(dto)
    assert "PENDING" in text and "2026-12-21" in text


def test_policy_unavailable_text_does_not_invent(db):
    text = facts.policy_unavailable_text()
    assert "contact HR" in text
