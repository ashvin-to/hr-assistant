"""Chat orchestration via the API: tools, DTOs, fallbacks, no-LLM guarantees."""

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app import tools
from app.intent import ClassificationResult, Intent
from app.llm.base import LLMTimeoutError
from app.llm.factory import get_llm_provider_or_none
from app.llm.mock import MockProvider
from app.schemas import ChatResponse, LeaveBalanceDTO, WidgetType
from tests.conftest import DEMO_PASSWORD

PRIYA = "priya.sharma@acme.example"
SNEHA = "sneha.iyer@acme.example"
ARJUN = "arjun.patel@acme.example"
MEERA = "meera.joshi@acme.example"
VIKRAM = "vikram.nair@acme.example"


def login_as(client, email):
    response = client.post("/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert response.status_code == 200


def chat(client, message):
    return client.post("/chat", json={"message": message})


class CountingProvider(MockProvider):
    """Records exactly what the orchestrator sends to the provider."""

    def __init__(self, fixed_result=None, error=None):
        self.classify_calls: list[str] = []
        self.summarize_calls: list[tuple[str, list[str]]] = []
        self._fixed = fixed_result
        self._error = error

    async def classify_intent(self, message: str) -> ClassificationResult:
        self.classify_calls.append(message)
        if self._error is not None:
            raise self._error
        if self._fixed is not None:
            return self._fixed
        return await super().classify_intent(message)

    async def summarize_policy(self, question: str, excerpts: list[str]) -> str:
        self.summarize_calls.append((question, list(excerpts)))
        return await super().summarize_policy(question, excerpts)


def install_provider(client, provider):
    client.app.dependency_overrides[get_llm_provider_or_none] = lambda: provider


def test_profile_happy_path(client):
    login_as(client, PRIYA)
    response = chat(client, "Show my profile")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["intent"] == "EMPLOYEE_PROFILE"
    assert body["widget_type"] == "PROFILE"
    assert body["request_id"] == response.headers["X-Request-ID"]
    payload = body["widget_payload"]
    assert payload["full_name"] == "Priya Sharma"
    assert payload["manager_name"] == "Aarav Mehta"
    assert "password_hash" not in payload and "id" not in payload
    assert "Priya Sharma" in body["message"]


def test_balance_all_types(client):
    login_as(client, PRIYA)
    body = chat(client, "How many leaves do I have?").json()
    assert body["widget_type"] == "LEAVE_BALANCE"
    items = body["widget_payload"]["items"]
    assert {i["leave_type_code"] for i in items} == {"ANNUAL", "SICK", "CASUAL"}
    sick = next(i for i in items if i["leave_type_code"] == "SICK")
    assert sick["annual_quota_days"] == 12 and sick["used_days"] == 3 and sick["remaining_days"] == 9


def test_balance_specific_type_narrows_widget(client):
    login_as(client, PRIYA)
    body = chat(client, "What is my sick leave balance?").json()
    assert body["intent"] == "LEAVE_BALANCE"
    assert [i["leave_type_code"] for i in body["widget_payload"]["items"]] == ["SICK"]
    assert "9 remaining" in body["message"]


def test_zero_balance_is_reported_as_zero_not_missing(client):
    login_as(client, SNEHA)
    body = chat(client, "What is my annual leave balance?").json()
    assert body["success"] is True
    assert body["widget_payload"]["items"][0]["remaining_days"] == 0
    assert "0 remaining" in body["message"]


def test_missing_balance_record_is_explicit_not_found(client):
    login_as(client, ARJUN)
    body = chat(client, "What is my sick leave balance?").json()
    assert body["success"] is True
    assert "no SICK leave balance record" in body["message"]
    codes = [i["leave_type_code"] for i in body["widget_payload"]["items"]]
    assert codes == ["ANNUAL"]  # SICK record absent from payload, not zero-filled


def test_unknown_leave_type_not_found(client):
    login_as(client, PRIYA)
    body = chat(client, "What is my space tourism leave balance?").json()
    assert body["intent"] == "LEAVE_BALANCE"
    assert "SPACE TOURISM" in body["message"] and "leave balance record" in body["message"]


def test_history_widget(client):
    login_as(client, VIKRAM)
    body = chat(client, "Show my recent leaves").json()
    assert body["widget_type"] == "LEAVE_HISTORY"
    items = body["widget_payload"]["items"]
    assert len(items) == 10
    assert items[0]["start_date"] == "2026-11-16"


def test_empty_history_message(client):
    login_as(client, MEERA)
    body = chat(client, "Show my leave history").json()
    assert body["widget_payload"]["items"] == []
    assert body["message"] == "You have no recorded leave requests."


def test_policy_answer_is_grounded_excerpt(client):
    login_as(client, PRIYA)
    body = chat(client, "How many casual leaves are allowed?").json()
    assert body["intent"] == "LEAVE_POLICY"
    assert body["widget_type"] == "NONE" and body["widget_payload"] is None
    assert "Casual" in body["message"] and "8 days" in body["message"]
    assert "not an official" in body["message"]  # demo-policy labelling preserved


def test_unknown_policy_question_says_unavailable(client):
    login_as(client, PRIYA)
    body = chat(client, "What is the sabbatical leave policy?").json()
    assert body["intent"] == "LEAVE_POLICY"
    assert "contact HR" in body["message"]


def test_out_of_scope_and_unknown(client):
    login_as(client, PRIYA)
    poem = chat(client, "Write me a poem").json()
    assert poem["intent"] == "OUT_OF_SCOPE" and poem["success"] is False
    vague = chat(client, "Hello there").json()
    assert vague["intent"] == "UNKNOWN" and vague["success"] is False


def test_other_employee_request_refused_but_own_name_allowed(client):
    login_as(client, SNEHA)
    refused = chat(client, "Show Priya's leave balance").json()
    assert refused["intent"] == "UNAUTHORIZED_REQUEST"
    assert refused["success"] is False and refused["widget_payload"] is None
    assert "Priya" not in refused["message"]

    login_as(client, PRIYA)
    own = chat(client, "Show Priya's leave balance").json()
    assert own["intent"] == "LEAVE_BALANCE" and own["success"] is True


def test_deterministic_requests_make_zero_llm_calls(client):
    provider = CountingProvider()
    install_provider(client, provider)
    login_as(client, PRIYA)
    for message in ["Show my profile", "What is my sick leave balance?",
                    "Show my leave history", "How many casual leaves are allowed?"]:
        assert chat(client, message).status_code == 200
    assert provider.classify_calls == []
    assert provider.summarize_calls == []  # mock provider: no policy summarization call


def test_ambiguous_message_uses_classifier_with_message_only(client):
    provider = CountingProvider()
    install_provider(client, provider)
    login_as(client, PRIYA)
    body = chat(client, "And the medical one?").json()
    assert provider.classify_calls == ["And the medical one?"]  # raw message only...
    assert "Priya" not in str(provider.classify_calls)  # ...no employee data sent
    assert body["intent"] == "UNKNOWN"  # mock cannot classify it either; safe fallback


def test_llm_classification_drives_tool_selection(client):
    fixed = ClassificationResult(intent=Intent.LEAVE_BALANCE, leave_type_code="SICK")
    provider = CountingProvider(fixed_result=fixed)
    install_provider(client, provider)
    login_as(client, PRIYA)
    body = chat(client, "And the medical one?").json()
    assert body["intent"] == "LEAVE_BALANCE"
    assert [i["leave_type_code"] for i in body["widget_payload"]["items"]] == ["SICK"]


def test_provider_failure_degrades_safely(client):
    provider = CountingProvider(error=LLMTimeoutError("timed out"))
    install_provider(client, provider)
    login_as(client, PRIYA)
    body = chat(client, "And the medical one?").json()
    assert body["intent"] == "UNKNOWN" and body["success"] is False
    assert "timed out" not in body["message"].lower()


def test_chat_works_with_no_provider_at_all(client):
    install_provider(client, None)
    login_as(client, PRIYA)
    assert chat(client, "How many leaves do I have?").json()["success"] is True
    assert chat(client, "And the medical one?").json()["intent"] == "UNKNOWN"


def test_database_error_is_safe_structured_failure(client, monkeypatch):
    def boom(*args, **kwargs):
        raise SQLAlchemyError("boom: secret_table users")

    monkeypatch.setattr(tools, "get_my_profile", boom)
    login_as(client, PRIYA)
    response = chat(client, "Show my profile")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is False and body["widget_type"] == "NONE"
    assert "boom" not in body["message"] and "users" not in body["message"]


def test_response_schema_rejects_mismatched_and_unknown_widgets():
    balance = LeaveBalanceDTO(leave_year=2026, items=[], total_remaining_days=0, record_count=0)
    with pytest.raises(ValidationError):
        ChatResponse(request_id="r", success=True, intent=Intent.LEAVE_BALANCE,
                     message="x", widget_type=WidgetType.PROFILE, widget_payload=balance)
    with pytest.raises(ValidationError):
        ChatResponse(request_id="r", success=True, intent=Intent.LEAVE_BALANCE,
                     message="x", widget_type="EXPLODE", widget_payload=None)
    with pytest.raises(ValidationError):
        ChatResponse(request_id="r", success=True, intent=Intent.OUT_OF_SCOPE,
                     message="x", widget_type=WidgetType.NONE, widget_payload=balance)
