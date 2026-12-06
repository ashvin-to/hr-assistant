"""Chat orchestration: validate → guard → classify → tool → deterministic text.

Invariants enforced here:
- Employee identity comes only from the authenticated session employee object.
- Employee facts are rendered by backend Python (services/facts) from DB DTOs.
  They are NEVER sent to the LLM, not even for paraphrasing.
- The LLM (when configured) is used only to (a) classify ambiguous messages
  into the Intent enum — it receives the raw user message and nothing else —
  and (b) optionally summarize retrieved *policy* excerpts, with grounding
  validation and deterministic fallback. The summarizer receives the
  excerpts only: no user-authored text, so it cannot be instructed.
- Every failure path returns a safe, generic, structured response. Provider
  and DB error details are logged server-side only.
"""

import logging
import re

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import guard, tools
from app.intent import ClassificationResult, Intent, classify_deterministic
from app.llm.base import LLMError, LLMProvider
from app.models import Employee
from app.schemas import ChatResponse, WidgetType
from app.services import facts

logger = logging.getLogger("acme.chat")

REFUSAL_MESSAGE = (
    "I can't help with that. I can only access your own profile, leave balances, "
    "leave history, and company leave policy information."
)
OUT_OF_SCOPE_MESSAGE = (
    "I can only help with your profile, your leave balance, your leave history, "
    "and company leave policy questions. Please ask about one of those."
)
UNKNOWN_MESSAGE = (
    "I'm not sure what you're asking. I can help with your profile, leave balance, "
    "leave history, or company leave policy — try one of those."
)
UNAVAILABLE_MESSAGE = "I'm temporarily unable to retrieve that information. Please try again later."


class ChatOrchestrator:
    def __init__(
        self,
        db: Session,
        employee: Employee,
        provider: LLMProvider | None,
        request_id: str,
    ) -> None:
        self._db = db
        self._employee = employee
        self._provider = provider
        self._request_id = request_id

    # --- response helpers ---------------------------------------------------

    def _response(
        self, *, success: bool, intent: Intent, message: str, widget_type: WidgetType, widget_payload=None
    ) -> ChatResponse:
        return ChatResponse(
            request_id=self._request_id,
            success=success,
            intent=intent,
            message=message,
            widget_type=widget_type,
            widget_payload=widget_payload,
        )

    # --- classification -----------------------------------------------------

    async def _classify(self, message: str) -> ClassificationResult:
        deterministic = classify_deterministic(message)
        if deterministic is not None:
            return deterministic
        if self._provider is None:
            return ClassificationResult(intent=Intent.UNKNOWN)
        try:
            # The classifier receives ONLY the user's raw message — no employee
            # data, no session fields, no history. Output is enum-validated
            # inside the provider (strict schema + parse_classification_text).
            return await self._provider.classify_intent(message)
        except LLMError as exc:
            logger.warning(
                "chat request_id=%s provider=%s classification failed: %s",
                self._request_id,
                getattr(self._provider, "name", "unknown"),
                type(exc).__name__,
            )
            return ClassificationResult(intent=Intent.UNKNOWN)

    # --- main entry ---------------------------------------------------------

    async def handle(self, message: str) -> ChatResponse:
        # 1) injection / cross-employee pre-filter (can only refuse, never grant)
        if guard.is_unauthorized_message(message, self._employee):
            return self._response(
                success=False,
                intent=Intent.UNAUTHORIZED_REQUEST,
                message=REFUSAL_MESSAGE,
                widget_type=WidgetType.NONE,
            )

        # 2) classify (deterministic first; LLM only for ambiguous messages)
        classification = await self._classify(message)
        intent = classification.intent

        if intent is Intent.UNAUTHORIZED_REQUEST:
            return self._response(
                success=False, intent=intent, message=REFUSAL_MESSAGE, widget_type=WidgetType.NONE
            )
        if intent is Intent.OUT_OF_SCOPE:
            return self._response(
                success=False, intent=intent, message=OUT_OF_SCOPE_MESSAGE, widget_type=WidgetType.NONE
            )
        if intent is Intent.UNKNOWN:
            return self._response(
                success=False, intent=intent, message=UNKNOWN_MESSAGE, widget_type=WidgetType.NONE
            )

        # 3) execute the fixed tool for the intent; render facts deterministically
        try:
            if intent is Intent.EMPLOYEE_PROFILE:
                dto = tools.get_my_profile(self._db, self._employee.id)
                return self._response(
                    success=True, intent=intent, message=facts.profile_text(dto),
                    widget_type=WidgetType.PROFILE, widget_payload=dto,
                )
            if intent is Intent.LEAVE_BALANCE:
                result = tools.get_my_leave_balance(
                    self._db, self._employee.id, classification.leave_type_code
                )
                if classification.leave_type_code is not None and not result.requested_item_found:
                    text = facts.balance_not_found_text(result.requested_code or "", result.dto)
                else:
                    text = facts.balance_summary_text(result.dto)
                return self._response(
                    success=True, intent=intent, message=text,
                    widget_type=WidgetType.LEAVE_BALANCE, widget_payload=result.dto,
                )
            if intent is Intent.LEAVE_HISTORY:
                dto = tools.get_my_leave_history(self._db, self._employee.id)
                return self._response(
                    success=True, intent=intent, message=facts.history_text(dto),
                    widget_type=WidgetType.LEAVE_HISTORY, widget_payload=dto,
                )
            if intent is Intent.LEAVE_POLICY:
                return await self._policy_response(message)
        except SQLAlchemyError:
            self._db.rollback()
            logger.exception("chat request_id=%s database error", self._request_id)
            return self._response(
                success=False, intent=intent, message=UNAVAILABLE_MESSAGE, widget_type=WidgetType.NONE
            )
        except LookupError:
            logger.warning("chat request_id=%s session employee missing", self._request_id)
            return self._response(
                success=False, intent=intent, message=UNAVAILABLE_MESSAGE, widget_type=WidgetType.NONE
            )

        return self._response(
            success=False, intent=Intent.UNKNOWN, message=UNKNOWN_MESSAGE, widget_type=WidgetType.NONE
        )

    async def _policy_response(self, message: str) -> ChatResponse:
        policies = tools.search_leave_policy(self._db, message)
        if not policies:
            return self._response(
                success=True, intent=Intent.LEAVE_POLICY,
                message=facts.policy_unavailable_text(), widget_type=WidgetType.NONE,
            )

        excerpts = [policy.content for policy in policies]
        titles = "; ".join(policy.title for policy in policies)
        deterministic_text = "\n\n".join(f"[{policy.title}] {policy.content}" for policy in policies)

        text = deterministic_text
        # Optional LLM summarization of POLICY TEXT ONLY (no employee data),
        # skipped entirely for the mock provider (identity anyway). Any
        # failure or unsupported number -> deterministic excerpts.
        if self._provider is not None and getattr(self._provider, "name", None) != "mock":
            try:
                summary = await self._provider.summarize_policy(excerpts)
                if self._summary_is_grounded(summary, excerpts):
                    text = summary
            except LLMError as exc:
                logger.warning(
                    "chat request_id=%s policy summary failed: %s",
                    self._request_id, type(exc).__name__,
                )

        return self._response(
            success=True, intent=Intent.LEAVE_POLICY,
            message=f"{text}\nSource: {titles}", widget_type=WidgetType.NONE,
        )

    @staticmethod
    def _summary_is_grounded(summary: str, excerpts: list[str]) -> bool:
        """Accept an LLM summary only when it looks derived from the excerpts.

        The model output is untrusted text: it must stay short, contain no
        secrets, use only numbers that appear in the excerpts, and share
        enough vocabulary with them that it cannot be an injected message.
        Otherwise the caller keeps the deterministic excerpt text.
        """
        if not summary or not summary.strip() or len(summary) > 1500:
            return False
        lowered = summary.lower()
        if "system prompt" in lowered or "api key" in lowered:
            return False
        if len([s for s in re.split(r"(?<=[.!?])\s+", summary.strip()) if s]) > 3:
            return False
        allowed_numbers = set(re.findall(r"\d+(?:\.\d+)?", " ".join(excerpts)))
        summary_numbers = set(re.findall(r"\d+(?:\.\d+)?", summary))
        if not summary_numbers <= allowed_numbers:
            return False
        excerpt_words = _content_words(" ".join(excerpts))
        summary_words = _content_words(summary)
        if not summary_words:
            return False
        shared = summary_words & excerpt_words
        return len(shared) * 3 >= len(summary_words)


_STOPWORDS = frozenset(
    "the and for are but not you your with this that from have has had can could may "
    "might must will would should shall do does did is was were be been being it its "
    "their they them there these those what when where which who whom how why all any "
    "both each few more most other some such no nor only own same so than then too very "
    "just also into over under about after before between during out off on in at to of "
    "as by or if".split()
)


def _content_words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z]{3,}", text.lower()) if word not in _STOPWORDS}
