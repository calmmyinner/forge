from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

from ..config import get_settings

# Soft circuit-breaker: after hard failures, skip LLM for a while and use offline fallback.
_llm_cooldown_until = 0.0


class LLMError(RuntimeError):
    pass


def llm_available() -> bool:
    settings = get_settings()
    if not settings.llm_ready:
        return False
    return time.time() >= _llm_cooldown_until


def trip_llm_breaker(seconds: float = 60.0) -> None:
    global _llm_cooldown_until
    _llm_cooldown_until = time.time() + seconds


async def chat(
    messages: list[dict[str, str]],
    *,
    model: str | None = None,
    temperature: float = 0.4,
    response_json: bool = False,
) -> str:
    settings = get_settings()
    if not settings.llm_ready:
        raise LLMError("LLM not configured")
    if not llm_available():
        raise LLMError("LLM temporarily unavailable (cooldown)")

    payload: dict[str, Any] = {
        "model": model or settings.openai_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": 8192,
    }
    if response_json:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    url = settings.openai_base_url.rstrip("/") + "/chat/completions"

    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code >= 500:
                trip_llm_breaker(90.0)
                raise LLMError(f"LLM HTTP {resp.status_code}: {resp.text[:400]}")
            if resp.status_code >= 400:
                raise LLMError(f"LLM HTTP {resp.status_code}: {resp.text[:400]}")
            data = resp.json()
            try:
                return data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as exc:
                raise LLMError(f"Unexpected LLM response: {data}") from exc
    except httpx.HTTPError as exc:
        trip_llm_breaker(90.0)
        raise LLMError(f"LLM network error: {exc}") from exc


def extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        return json.loads(match.group(0))
    raise LLMError("Failed to parse JSON from model output")


def extract_html(text: str) -> str:
    text = text.strip()
    fence = re.search(r"```(?:html)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    if "<!DOCTYPE" in text.upper() or "<html" in text.lower():
        start = text.lower().find("<!doctype")
        if start < 0:
            start = text.lower().find("<html")
        text = text[start:]
    if not text.lower().startswith("<!doctype"):
        if "<html" in text.lower():
            text = "<!DOCTYPE html>\n" + text[text.lower().find("<html") :]
        else:
            text = (
                "<!DOCTYPE html>\n<html lang=\"zh-CN\"><head><meta charset=\"UTF-8\">"
                "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">"
                f"<title>Generated App</title></head><body>{text}</body></html>"
            )
    return text.strip()


def html_is_complete(html: str) -> bool:
    """A runnable page has a body and some visible text. Truncated CSS-only output is not."""
    low = html.lower()
    if "<body" not in low or "</body>" not in low or "</html>" not in low:
        return False
    visible = re.sub(r"<style[\s\S]*?</style>", " ", html, flags=re.I)
    visible = re.sub(r"<script[\s\S]*?</script>", " ", visible, flags=re.I)
    visible = re.sub(r"<[^>]+>", " ", visible)
    visible = re.sub(r"\s+", "", visible)
    return len(visible) >= 4
