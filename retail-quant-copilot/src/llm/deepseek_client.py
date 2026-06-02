"""DeepSeek API client using the OpenAI-compatible chat endpoint."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_DEEPSEEK_MODEL = "deepseek-chat"


class DeepSeekAPIError(RuntimeError):
    """Raised when DeepSeek cannot return a usable response."""


@dataclass(frozen=True)
class DeepSeekConfig:
    """Runtime configuration for DeepSeek chat calls."""

    api_key: str
    base_url: str = DEFAULT_DEEPSEEK_BASE_URL
    model: str = DEFAULT_DEEPSEEK_MODEL
    timeout: float = 45.0


def has_deepseek_configured() -> bool:
    """Return whether a DeepSeek API key is configured."""
    return bool(os.getenv("DEEPSEEK_API_KEY"))


def get_deepseek_config() -> DeepSeekConfig:
    """Build DeepSeek configuration from environment variables."""
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise DeepSeekAPIError("DEEPSEEK_API_KEY is not configured.")
    return DeepSeekConfig(
        api_key=api_key,
        base_url=os.getenv("DEEPSEEK_BASE_URL", DEFAULT_DEEPSEEK_BASE_URL).rstrip("/"),
        model=os.getenv("DEEPSEEK_MODEL", DEFAULT_DEEPSEEK_MODEL).strip() or DEFAULT_DEEPSEEK_MODEL,
        timeout=float(os.getenv("DEEPSEEK_TIMEOUT", "45")),
    )


def _chat_url(base_url: str) -> str:
    """Return the OpenAI-compatible chat completions endpoint."""
    return f"{base_url.rstrip('/')}/chat/completions"


def call_deepseek_chat(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.2,
    max_tokens: int = 1200,
    config: DeepSeekConfig | None = None,
) -> str:
    """Call DeepSeek Chat Completions and return assistant text."""
    resolved = config or get_deepseek_config()
    payload: dict[str, Any] = {
        "model": resolved.model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    request = Request(
        _chat_url(resolved.base_url),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {resolved.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=resolved.timeout) as response:  # noqa: S310 - user-configured API host.
            raw = response.read().decode("utf-8")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise DeepSeekAPIError(f"DeepSeek HTTP {exc.code}: {detail[:500]}") from exc
    except URLError as exc:
        raise DeepSeekAPIError(f"DeepSeek network error: {exc.reason}") from exc
    except TimeoutError as exc:
        raise DeepSeekAPIError("DeepSeek request timed out.") from exc

    try:
        data = json.loads(raw)
        choices = data.get("choices") or []
        content = choices[0]["message"]["content"]
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise DeepSeekAPIError("DeepSeek returned an unexpected response shape.") from exc

    if not str(content).strip():
        raise DeepSeekAPIError("DeepSeek returned an empty response.")
    return str(content).strip()
