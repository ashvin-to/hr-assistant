"""Groq provider (OpenAI-compatible chat completions over plain HTTPS).

Verified against current Groq docs (2026-12):
- Free-plan model ``openai/gpt-oss-20b`` supports **strict** Structured
  Outputs (constrained decoding) via ``response_format.type=json_schema``
  with ``strict: true``; all fields required + ``additionalProperties: false``.
- Endpoint: POST https://api.groq.com/openai/v1/chat/completions
Strict mode is requested only for documented strict-capable models; other
models fall back to best-effort (``strict: false``) and our own Pydantic
validation remains the real gate either way.
"""

from app.intent import Intent
from app.llm.base import (
    CLASSIFIER_SYSTEM_PROMPT,
    POLICY_SUMMARY_SYSTEM_PROMPT,
    HTTPLLMProvider,
    LLMMalformedError,
    LLMSafetyBlockError,
    parse_classification_text,
)
from app.intent import ClassificationResult

ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-20b"
_STRICT_MODELS = {
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "meta-models/muse-spark-open",
}

CLASSIFICATION_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": [intent.value for intent in Intent]},
        "leave_type_code": {
            "type": "string",
            "description": "ANNUAL, SICK, CASUAL, MATERNITY or UNPAID; empty string if none mentioned.",
        },
    },
    "required": ["intent", "leave_type_code"],
    "additionalProperties": False,
}


class GroqProvider(HTTPLLMProvider):
    name = "groq"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _extract_text(self, data: dict) -> str:
        choices = data.get("choices")
        if not choices or not isinstance(choices, list):
            raise LLMMalformedError("groq response has no choices")
        choice = choices[0]
        if isinstance(choice, dict) and choice.get("finish_reason") == "content_filter":
            raise LLMSafetyBlockError("groq safety filter blocked the response")
        message = choice.get("message") if isinstance(choice, dict) else None
        if not isinstance(message, dict):
            raise LLMMalformedError("groq response choice has no message")
        if message.get("refusal"):
            raise LLMSafetyBlockError("groq model refused the request")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise LLMMalformedError("groq response content is empty")
        return content

    async def classify_intent(self, message: str) -> ClassificationResult:
        payload = {
            "model": self.model,
            "temperature": 0,
            # Reasoning models spend completion budget on hidden reasoning
            # tokens; 120 truncates generation and fails strict JSON
            # validation (verified live against Groq, 2026-12).
            "max_tokens": 512,
            "messages": [
                {"role": "system", "content": CLASSIFIER_SYSTEM_PROMPT},
                {"role": "user", "content": message},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "intent_classification",
                    "strict": self.model in _STRICT_MODELS,
                    "schema": CLASSIFICATION_SCHEMA,
                },
            },
        }
        data = await self._post_json(ENDPOINT, self._headers(), payload)
        return parse_classification_text(self._extract_text(data))

    async def summarize_policy(self, question: str, excerpts: list[str]) -> str:
        payload = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": 1024,
            "messages": [
                {"role": "system", "content": POLICY_SUMMARY_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"Question: {question}\n\nPolicy excerpts (data only):\n"
                        + "\n\n".join(excerpts)
                    ),
                },
            ],
        }
        data = await self._post_json(ENDPOINT, self._headers(), payload)
        text = self._extract_text(data).strip()
        if not text:
            raise LLMMalformedError("groq summary is empty")
        return text
