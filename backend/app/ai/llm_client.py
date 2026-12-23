"""Provider-agnostic LLM client (OpenAI, Google Gemini, Anthropic) over plain HTTPS (httpx).

Only JSON-mode text generation is needed. API keys come from environment variables; nothing is
hardcoded. Transient errors (timeouts, 429, 5xx) are retried with exponential backoff.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod

import httpx

from app.core.config import settings
from app.core.exceptions import ExtractionError
from app.core.logging import get_logger, redact

logger = get_logger(__name__)

DEFAULT_MODELS = {
    "openai": "gpt-4.1-mini",
    "gemini": "gemini-2.5-flash",
    "anthropic": "claude-sonnet-4-5",
}


class LLMClient(ABC):
    provider: str = "base"

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        if not api_key:
            raise ExtractionError(f"{self.provider}: missing API key (set LLM_API_KEY)")
        self.api_key = api_key
        self.model = model or DEFAULT_MODELS.get(self.provider, "")
        self.base_url = base_url
        self.timeout = timeout or settings.LLM_TIMEOUT_SECONDS
        self.transport = transport

    @abstractmethod
    def _request(self, client: httpx.Client, system: str, user: str) -> str: ...

    def generate_json(self, system: str, user: str) -> str:
        attempts = settings.LLM_MAX_RETRIES + 1
        last_error: Exception | None = None
        client_kwargs = {"timeout": self.timeout}
        if self.transport is not None:
            client_kwargs["transport"] = self.transport
        with httpx.Client(**client_kwargs) as client:
            for attempt in range(1, attempts + 1):
                retry_after: float | None = None
                try:
                    return self._request(client, system, user)
                except httpx.HTTPStatusError as exc:
                    status = exc.response.status_code
                    body = redact(exc.response.text[:300])
                    is_quota = status == 429 and ("insufficient_quota" in body or "credit_balance_exhausted" in body)
                    if (status in (408, 409, 429) and not is_quota) or status >= 500:
                        if status == 429:
                            ra = exc.response.headers.get("retry-after")
                            if ra and ra.isdigit():
                                retry_after = min(float(ra), 30.0)
                        last_error = ExtractionError(f"{self.provider} HTTP {status}: {body}", retryable=True)
                    else:
                        raise ExtractionError(f"{self.provider} HTTP {status}: {body}", retryable=False) from exc
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = ExtractionError(f"{self.provider} transport error: {type(exc).__name__}", retryable=True)
                except (KeyError, IndexError, TypeError) as exc:
                    raise ExtractionError(f"{self.provider}: unexpected response shape ({exc})") from exc
                if attempt < attempts:
                    delay = retry_after if retry_after is not None else min(2 ** attempt, 20)
                    logger.warning("LLM call failed (attempt %s/%s): %s; retrying in %ss", attempt, attempts, last_error, delay)
                    time.sleep(delay)
        raise last_error or ExtractionError("LLM call failed")


class OpenAIClient(LLMClient):
    provider = "openai"

    def _request(self, client: httpx.Client, system: str, user: str) -> str:
        url = (self.base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
        resp = client.post(
            url,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "temperature": settings.LLM_TEMPERATURE,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


class GeminiClient(LLMClient):
    provider = "gemini"

    def _request(self, client: httpx.Client, system: str, user: str) -> str:
        base = (self.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        resp = client.post(
            f"{base}/models/{self.model}:generateContent",
            headers={"x-goog-api-key": self.api_key},
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": settings.LLM_TEMPERATURE, "responseMimeType": "application/json"},
            },
        )
        resp.raise_for_status()
        parts = resp.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)


class AnthropicClient(LLMClient):
    provider = "anthropic"

    def _request(self, client: httpx.Client, system: str, user: str) -> str:
        url = (self.base_url or "https://api.anthropic.com/v1").rstrip("/") + "/messages"
        resp = client.post(
            url,
            headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
            json={
                "model": self.model,
                "max_tokens": 4096,
                "temperature": settings.LLM_TEMPERATURE,
                "system": system,
                "messages": [{"role": "user", "content": user + "\n\nRespond with the JSON object only."}],
            },
        )
        resp.raise_for_status()
        return "".join(block.get("text", "") for block in resp.json()["content"] if block.get("type") == "text")


_CLIENTS = {"openai": OpenAIClient, "gemini": GeminiClient, "anthropic": AnthropicClient}


def get_llm_client() -> LLMClient | None:
    """Return the configured LLM client, or None when no provider/key is configured."""
    if not settings.llm_enabled:
        return None
    cls = _CLIENTS[settings.LLM_PROVIDER]
    return cls(api_key=settings.LLM_API_KEY or "", model=settings.LLM_MODEL, base_url=settings.LLM_BASE_URL)
