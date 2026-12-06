"""Offline mock provider (default). No network, no API key.

Classification delegates to the same deterministic rules the orchestrator
uses first, so mock mode behaves sensibly end-to-end (including ambiguous
messages, which resolve to UNKNOWN). Policy summarization is the identity
function: excerpts are returned unchanged.
"""

from app.intent import ClassificationResult, Intent, classify_deterministic


class MockProvider:
    name = "mock"

    async def classify_intent(self, message: str) -> ClassificationResult:
        result = classify_deterministic(message)
        return result if result is not None else ClassificationResult(intent=Intent.UNKNOWN)

    async def summarize_policy(self, question: str, excerpts: list[str]) -> str:
        return "\n\n".join(excerpts)
