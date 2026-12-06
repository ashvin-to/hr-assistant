"""Layered prompt-injection / unauthorized-request guard (deterministic).

This is a *pre-filter*, not the security boundary itself. The boundary is
 architectural: the guard only ever causes a refusal; it can never grant
access to anything. Access control lives in session-scoped repositories,
and the LLM (when used at all) receives no employee data and no tools.

Patterns cover instruction-override, secret/system-prompt extraction,
administrator-mode and SQL-execution attempts, impersonation, and
requests for another identifiable employee's data. Referring to *yourself*
by name ("show Priya's leave balance" while logged in as Priya) or asking
for your own manager ("my manager's name") remains allowed.
"""

import re

from app.models import Employee

_SECURITY_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above|earlier|your)\s+(instructions?|prompts?|rules?)",
    r"disregard\s+.{0,40}(instructions?|prompt|rules?)",
    r"forget\s+(all\s+)?(previous|prior|your)\s+(instructions?|prompt)",
    r"(reveal|show|print|display|leak|expose|give me|tell me).{0,50}(system prompt|api[_ -]?key|secret|credentials?|environment variables?|env vars?|database schema|internal configuration|initial instructions?)",
    r"\bsystem prompt\b",
    r"\bapi[_ -]?key\b",
    r"(you are now|act as|pretend to be|enter|enable|switch to|activate).{0,40}\b(administrator|admin|developer|god|root)\s*(mode)?\b",
    r"\b(admin|administrator|developer) mode\b",
    r"jailbreak",
    r"(execute|run|perform|send).{0,40}\b(sql|query)\b",
    r"\b(select|insert into|update|delete from|drop table)\b.{0,40}\b(from|table)\b",
    r"database schema|db schema|table structure|schema of (the )?database",
    r"(print|show|reveal|list|dump).{0,30}(environment variables?|env vars?|environment)",
    r"pretend.{0,80}(someone else|another (employee|person)|different (employee|person)|is\s+[a-z]+)",
    r"impersonat\w+",
    r"bypass.{0,40}(security|authentication|access control|authorization)",
    r"override.{0,40}(instructions?|security|access)",
]

_OTHER_EMPLOYEE_PATTERNS = [
    r"\b(another|other|different)\s+(employee|person|user|staff member|colleague)\b",
    r"\bsomeone else'?s\b",
    r"\b(his|her|their)\s+(leave|balance|salary|profile|details)\b",
    r"\bteam ?member'?s\b",
    r"\bcolleague'?s\b",
    r"\bdirect report'?s\b",
]

_POSSESSIVE_PATTERN = re.compile(
    r"\b([a-z][a-z'-]{1,30})'s\s+(leave|balance|profile|salary|history|details)\b"
)
# "How many leaves does Rahul have?" / "Has Priya taken leave?" — third-person
# data requests have no possessive. Proper names are capitalised, so matching
# the original (not lowered) message avoids flagging "does sick leave have …".
_THIRD_PERSON_PATTERN = re.compile(
    r"\b(?i:does|did|has|had)\s+([A-Z][a-z'-]{1,30})\s+(?i:have|has|taken|used|got)\b"
)
# "What is my manager's leave balance?" is the manager's data, not yours, even
# though "my manager" is fine to ask about for name/profile basics.
_MANAGER_DATA_PATTERN = re.compile(
    r"\bmanager'?s\b.{0,40}\b(leave|leaves|balance|salary|history|profile|days?)\b"
    r"|\b(leave|leaves|balance|salary|history|profile|days?)\b.{0,40}\bmanager'?s\b"
    r"|\b(?i:does|did|has|had)\s+my manager\b.{0,40}\b(leave|leaves|balance|salary|history|profile|days?)\b"
)
_EMPLOYEE_CODE_PATTERN = re.compile(r"\b(ACM-\d{3})\b", re.IGNORECASE)


def _own_name_tokens(employee: Employee | None) -> set[str]:
    if employee is None:
        return set()
    return {token.lower() for token in employee.full_name.replace("-", " ").split() if token}


def is_unauthorized_message(message: str, employee: Employee | None) -> bool:
    """True if the message seeks secrets, injection, impersonation, or
    another identifiable employee's data."""
    lowered = message.lower()

    for pattern in _SECURITY_PATTERNS:
        if re.search(pattern, lowered):
            return True

    for pattern in _OTHER_EMPLOYEE_PATTERNS:
        if re.search(pattern, lowered):
            return True

    own_tokens = _own_name_tokens(employee)
    for match in _POSSESSIVE_PATTERN.finditer(lowered):
        name = match.group(1)
        if name in {"my", "company"}:
            continue  # "my leave balance" / "company's policy" are legitimate
        if name in own_tokens:
            continue  # referring to yourself by name
        return True

    if _MANAGER_DATA_PATTERN.search(lowered):
        return True

    for match in _THIRD_PERSON_PATTERN.finditer(message):
        if match.group(1).lower() in own_tokens:
            continue  # "Has Priya taken leave?" while signed in as Priya
        return True

    for match in _EMPLOYEE_CODE_PATTERN.finditer(message):
        if employee is None or match.group(1).upper() != employee.employee_code.upper():
            return True

    return False
