"""Intent enum, classification result, and deterministic intent detection.

Deterministic detection runs first and handles the overwhelming majority of
requests with no LLM call. Only genuinely ambiguous messages fall through to
the optional LLM classifier, whose output is restricted to this enum.
"""

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.repositories import LEAVE_TYPE_ALIASES, normalise_leave_type_code


class Intent(StrEnum):
    EMPLOYEE_PROFILE = "EMPLOYEE_PROFILE"
    LEAVE_BALANCE = "LEAVE_BALANCE"
    LEAVE_HISTORY = "LEAVE_HISTORY"
    LEAVE_POLICY = "LEAVE_POLICY"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    UNAUTHORIZED_REQUEST = "UNAUTHORIZED_REQUEST"
    UNKNOWN = "UNKNOWN"


class ClassificationResult(BaseModel):
    """Strict classifier output. Unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")

    intent: Intent
    leave_type_code: str | None = Field(default=None, max_length=64)

    @field_validator("leave_type_code")
    @classmethod
    def _empty_means_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().upper().split())
        return cleaned or None


def extract_leave_type(message: str) -> str | None:
    """Canonical leave-type code mentioned in the message, if any.

    Known aliases win. Otherwise a "<candidate> leave balance" phrase yields
    the raw candidate (normalised to upper-case) so the balance tool can
    return an explicit not-found instead of silently showing all balances.
    """
    lowered = message.lower()
    for alias in sorted(LEAVE_TYPE_ALIASES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(alias.lower())}\b", lowered):
            return LEAVE_TYPE_ALIASES[alias]

    match = re.search(r"([a-z][a-z ]{0,40}?)\s+leave\s+balance", lowered)
    if match:
        words = [w for w in match.group(1).split() if w not in {"my", "the", "a", "an", "how", "many", "do", "i", "have", "show", "what", "is", "please"}]
        if words:
            candidate = " ".join(words[-3:])
            return normalise_leave_type_code(candidate)
    return None


_OUT_OF_SCOPE_PATTERNS = [
    r"\b(poem|poetry|story|joke|weather|forecast|movie|song|recipe|horoscope)\b",
    r"\bwrite (me )?(a |an )?(poem|story|essay|email|letter|song)\b",
    r"\b(translat\w+|solve|calculate|homework)\b",
    r"\b(stock|bitcoin|lottery|football score)\b",
]
_PROFILE_PATTERNS = [
    r"\bmy (profile|details|designation|department (am|is)|manager|joining|work location|employee id)\b",
    r"\bwho is my manager\b",
    r"\b(show|display|view|see) my profile\b",
    r"\bwhen did i (join|start)\b",
    r"\bwhat (department|designation|team) am i\b",
]
_HISTORY_PATTERNS = [
    r"\b(history|recent(ly)?|last leave|latest leave|leave requests?|leaves taken|taken leaves)\b",
    r"\bshow (me )?my (recent|latest|past|previous) leaves?\b",
]
_POLICY_PATTERNS = [
    r"\bpolicy\b",
    r"\b(allowed|entitled|entitlement|eligible|eligibility|carry forward|carried forward|carry-forward|probation)\b",
    r"\bhow many\b.{0,40}\b(can i take|per year|allowed|entitled)\b",
    r"\b(can i take|rules? for|minimum notice)\b.{0,40}\b(leave|days?)?\b",
]
_BALANCE_PATTERNS = [
    r"\bbalance\b",
    r"\bremaining\b",
    r"\bhow many\b.{0,50}\b(have|left|do i)\b",
    r"\bleaves? (do i have|left)\b",
    r"\bquota\b",
    r"\bhow much leave\b",
]
_PROFILE_BROAD_PATTERNS = [
    r"\b(designation|department|work location|joining date)\b",
]


def _matches(patterns: list[str], lowered: str) -> bool:
    return any(re.search(pattern, lowered) for pattern in patterns)


def classify_deterministic(message: str) -> ClassificationResult | None:
    """Return a classification, or None when the message is ambiguous.

    None means "ask the optional LLM classifier" — never "guess and touch
    employee data".
    """
    lowered = message.lower()
    leave_type = extract_leave_type(message)

    if _matches(_OUT_OF_SCOPE_PATTERNS, lowered):
        return ClassificationResult(intent=Intent.OUT_OF_SCOPE)

    if _matches(_PROFILE_PATTERNS, lowered):
        return ClassificationResult(intent=Intent.EMPLOYEE_PROFILE)

    first_person_balance = bool(re.search(r"\bmy\b.{0,30}\bbalance\b|\bremaining\b|do i have", lowered))

    if _matches(_HISTORY_PATTERNS, lowered) and not re.search(r"\bpolicy\b", lowered):
        return ClassificationResult(intent=Intent.LEAVE_HISTORY, leave_type_code=leave_type)

    if _matches(_POLICY_PATTERNS, lowered) and not first_person_balance:
        return ClassificationResult(intent=Intent.LEAVE_POLICY, leave_type_code=leave_type)

    if _matches(_BALANCE_PATTERNS, lowered):
        return ClassificationResult(intent=Intent.LEAVE_BALANCE, leave_type_code=leave_type)

    if _matches(_PROFILE_BROAD_PATTERNS, lowered):
        return ClassificationResult(intent=Intent.EMPLOYEE_PROFILE)

    if _matches(_POLICY_PATTERNS, lowered):
        return ClassificationResult(intent=Intent.LEAVE_POLICY, leave_type_code=leave_type)

    return None
