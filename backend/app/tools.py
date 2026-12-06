"""Predefined, narrowly-scoped backend tools — the ONLY way chat reaches data.

Each employee tool takes ``employee_id`` from the authenticated session
object (resolved server-side from the JWT) and nothing else. There is no
parameter anywhere for a target employee, a table name, or SQL. The LLM
has no handle to these functions except by choosing an intent enum value;
the orchestrator maps enums to these fixed calls.
"""

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app import repositories
from app.models import Employee, LeavePolicy
from app.repositories import CURRENT_LEAVE_YEAR, normalise_leave_type_code
from app.schemas import EmployeeProfileDTO, LeaveBalanceDTO, LeaveHistoryDTO
from app.services import facts

_STOPWORDS = {
    "how", "many", "much", "what", "is", "are", "the", "a", "an", "do", "i", "have",
    "can", "take", "leave", "leaves", "policy", "policies", "day", "days", "my", "me",
    "about", "tell", "show", "give", "please", "allowed", "get", "got", "does", "did",
    "were", "was", "for", "and", "with", "from", "this", "that",
}


def get_my_profile(db: Session, employee_id: int) -> EmployeeProfileDTO:
    employee = repositories.get_my_profile(db, employee_id)
    if employee is None:  # session employee vanished mid-session; caller converts to a safe failure
        raise LookupError("session employee not found")
    return facts.to_profile_dto(employee)


@dataclass(frozen=True)
class BalanceResult:
    dto: LeaveBalanceDTO
    requested_code: str | None
    requested_item_found: bool


def get_my_leave_balance(
    db: Session, employee_id: int, leave_type: str | None = None
) -> BalanceResult:
    """Balance summary, optionally narrowed to one leave type.

    - No type asked: full summary DTO.
    - Type asked and a record exists (even with 0 remaining): DTO narrowed
      to that single record, ``requested_item_found=True``.
    - Type asked and NO record exists: full summary DTO returned for context
      but ``requested_item_found=False`` so the orchestrator must say
      "no record" — never present this as a zero balance.
    """
    all_rows = repositories.get_my_leave_balances(db, employee_id, CURRENT_LEAVE_YEAR)
    full_dto = facts.to_balance_dto(all_rows, CURRENT_LEAVE_YEAR)
    if leave_type is None:
        return BalanceResult(dto=full_dto, requested_code=None, requested_item_found=True)

    code = normalise_leave_type_code(leave_type)
    row = next(((b, t) for b, t in all_rows if t.code == code), None)
    if row is None:
        return BalanceResult(dto=full_dto, requested_code=code, requested_item_found=False)

    item = facts.balance_item(row[0], row[1])
    dto = LeaveBalanceDTO(
        leave_year=CURRENT_LEAVE_YEAR,
        items=[item],
        total_remaining_days=item.remaining_days,
        record_count=1,
    )
    return BalanceResult(dto=dto, requested_code=code, requested_item_found=True)


def get_my_leave_history(db: Session, employee_id: int, limit: int = 10) -> LeaveHistoryDTO:
    rows = repositories.get_my_leave_history(db, employee_id, limit=limit)
    return facts.to_history_dto(rows)


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z]+", text.lower()) if len(t) >= 3 and t not in _STOPWORDS]


def search_leave_policy(db: Session, question: str) -> list[LeavePolicy]:
    """Keyword retrieval over ACTIVE demonstration policy records only.

    Scores keyword-field hits highest, then title, then capped content hits.
    Returns at most 2 policies, and only when the best score clears a
    threshold — below it the orchestrator must answer "unavailable", not guess.
    """
    query_tokens = set(_tokens(question))
    if not query_tokens:
        return []

    scored: list[tuple[int, LeavePolicy]] = []
    for policy in repositories.list_active_policies(db):
        score = 0
        score += 3 * len(query_tokens & set(_tokens(policy.keywords)))
        score += 2 * len(query_tokens & set(_tokens(policy.title)))
        content_tokens = _tokens(policy.content)
        for token in query_tokens:
            score += min(content_tokens.count(token), 3)
        if score >= 3:
            scored.append((score, policy))

    scored.sort(key=lambda pair: (-pair[0], pair[1].code))
    return [policy for _score, policy in scored[:2]]
