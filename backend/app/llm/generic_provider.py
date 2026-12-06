"""Generic OpenAI-compatible provider — works for `local` servers and any
other provider that speaks the OpenAI chat-completions shape (LM Studio,
Ollama, vLLM, llama.cpp server, hosted gateways, …).

Configured entirely by environment: base URI + API key (optional for local)
+ model name (+ optional display name). Uses JSON-object response mode
(widest compatibility) — our own strict Pydantic validation of the
classification output remains the gate, exactly as with Groq/Gemini.

Security note: the base URI comes from server-side environment (operator
controlled), never from user input. Intended for loopback/local servers or
trusted HTTPS endpoints.
"""

from urllib.parse import urlparse

from app.intent import ClassificationResult
from app.llm.base import (
    CLASSIFIER_SYSTEM_PROMPT,
    POLICY_SUMMARY_SYSTEM_PROMPT,
    HTTPLLMProvider,
    LLMConfigError,
    LLMMalformedError,
    LLMSafetyBlockError,
    parse_classification_text,
)


class GenericProvider(HTTPLLMProvider):
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str = "",
        model: str,
        name: str = "generic",
        **kwargs,
    ) -> None:
        parsed = urlparse(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise LLMConfigError(f"invalid LLM base URL: {base_url!r}")
        if not model:
            raise LLMConfigError("LLM_MODEL is required for generic/local provider")
        self.name = name or "generic"
        self.endpoint_url = base_url.rstrip("/") + "/chat/completions"
        super().__init__(api_key=api_key, model=model, allow_empty_api_key=True, **kwargs)
        self._api_key = api_key

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _extract_text(self, data: dict) -> str:
        choices = data.get("choices")
        if not choices or not isinstance(choices, list):
            raise LLMMalformedError("generic provider response has no choices")
        choice = choices[0]
        if isinstance(choice, dict) and choice.get("finish_reason") in ("content_filter", "safety"):
            raise LLMSafetyBlockError("provider safety filter blocked the response")
        message = choice.get("message") if isinstance(choice, dict) else None
        if not isinstance(message, dict):
            raise LLMMalformedError("provider response choice has no message")
        if message.get("refusal"):
            raise LLMSafetyBlockError("model refused the request")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise LLMMalformedError("provider response content is empty")
        return content

    async def classify_intent(self, message: str) -> ClassificationResult:
        payload = {
            "model": self.model,
            "temperature": 0,
            # Reasoning-capable local models also spend budget on thinking.
            "max_tokens": 512,
            "messages": [
                {
                    "role": "system",
                    "content": CLASSIFIER_SYSTEM_PROMPT
                    + '\nRespond with JSON only: {"intent": "...", "leave_type_code": "..."}',
                },
                {"role": "user", "content": message},
            ],
            "response_format": {"type": "json_object"},
        }
        data = await self._post_json(self.endpoint_url, self._headers(), payload)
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
        data = await self._post_json(self.endpoint_url, self._headers(), payload)
        text = self._extract_text(data).strip()
        if not text:
            raise LLMMalformedError("provider summary is empty")
        return text
