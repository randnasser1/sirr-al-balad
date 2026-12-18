"""One small wrapper for every model call: JSON replies, retries and rate limits.

`model` may be one model name, or a list of them (a fallback chain, used by the public game):
each is tried in turn, and one that is overloaded or out of its free daily quota rests for a
while so the next player's call goes straight to a model that works.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from functools import lru_cache

from langchain_openai import ChatOpenAI

from . import config

log = logging.getLogger(__name__)


class QuotaExhausted(RuntimeError):
    """Every model in the fallback chain is resting (quota used up or overloaded)."""


@lru_cache(maxsize=16)
def _client(provider: str, model: str, max_tokens: int, temperature: float,
            reasoning: str, max_retries: int = 8, timeout: int = 120) -> ChatOpenAI:
    s = config.provider_settings(provider, model)
    if not s["api_key"]:
        raise RuntimeError(
            f"No API key for {s['provider']}. Copy .env.example to .env and add your free key."
        )
    kwargs: dict = {}
    if reasoning:
        kwargs["reasoning_effort"] = reasoning
    return ChatOpenAI(
        model=s["model"],
        base_url=s["base_url"],
        api_key=s["api_key"],
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=max_retries,  # backs off on 429s from free tiers
        timeout=timeout,
        model_kwargs={"response_format": {"type": "json_object"}},
        **kwargs,
    )


def _default_reasoning(provider: str) -> str:
    default = ""  # set LLM_REASONING=low|medium|high for models that support it
    return os.getenv("LLM_REASONING", default)


def parse_json(text: str) -> dict | None:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return None
        try:
            value = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    return value if isinstance(value, dict) else None


def chat_json(system: str, messages: list[tuple[str, str]] | str, *,
              max_tokens: int = 600, temperature: float = 0.8, retries: int = 2,
              provider: str | None = None, model: str | list[str] | tuple[str, ...] | None = None) -> dict:
    """Send a system prompt plus messages and return the JSON object the model replies with.

    `messages` is either one user message or a list of (role, text) with role "human" or "ai".
    Returns {} if no valid JSON came back.
    """
    if isinstance(model, (list, tuple)):
        return _chat_chain(system, messages, list(model), max_tokens=max_tokens, temperature=temperature)
    s = config.provider_settings(provider, model)
    turns = [("human", messages)] if isinstance(messages, str) else list(messages)
    prompt = [("system", system), *turns]
    reasoning = _default_reasoning(s["provider"])
    for attempt in range(retries + 1):
        try:
            reply = _client(s["provider"], s["model"], max_tokens, temperature, reasoning).invoke(prompt)
        except Exception as exc:  # noqa: BLE001 - network, quota or a rejected option
            if reasoning and "reasoning" in str(exc).lower():
                log.info("Model rejected reasoning_effort; retrying without it")
                reasoning = ""
                continue
            log.warning("LLM call failed (attempt %d): %s", attempt + 1, exc)
            if attempt == retries:
                raise
            continue
        parsed = parse_json(str(reply.content))
        if parsed is not None:
            return parsed
        log.warning("Invalid JSON from model (attempt %d): %.200s", attempt + 1, reply.content)
    return {}


# ---------- fallback chain ----------

_resting: dict[str, float] = {}  # chain entry -> time it may be tried again
_lock = threading.Lock()


def _rest_seconds(exc: Exception) -> float:
    """How long a model should rest after this error."""
    status = getattr(exc, "status_code", None)
    text = str(exc).lower()
    if status == 429 or "resource_exhausted" in text or "quota" in text:
        return 3600 if ("perday" in text or "per day" in text or "daily" in text) else 60
    if status in (400, 404):  # the model or an option is not available on this key
        return 6 * 3600
    return 20  # overloaded (503), server error or timeout


def _split(entry: str) -> tuple[str | None, str]:
    if ":" in entry and entry.split(":", 1)[0] in config.PRESETS:
        provider, model = entry.split(":", 1)
        return provider, model
    return None, entry


def _chat_chain(system: str, messages: list[tuple[str, str]] | str, chain: list[str], *,
                max_tokens: int, temperature: float) -> dict:
    turns = [("human", messages)] if isinstance(messages, str) else list(messages)
    prompt = [("system", system), *turns]
    now = time.time()
    with _lock:
        ready = [m for m in chain if _resting.get(m, 0) <= now]
    if not ready:  # all resting: try the one that recovers first rather than failing outright
        ready = sorted(chain, key=lambda m: _resting.get(m, 0))[:1]
    last: Exception | None = None
    for entry in ready:
        provider, model = _split(entry)
        s = config.provider_settings(provider, model)
        if not s["api_key"]:
            continue
        for _ in range(2):  # a second try only for a reply that was not valid JSON
            try:
                reply = _client(s["provider"], s["model"], max_tokens, temperature, "", 0, 45).invoke(prompt)
            except Exception as exc:  # noqa: BLE001
                rest = _rest_seconds(exc)
                with _lock:
                    _resting[entry] = time.time() + rest
                log.warning("%s unavailable, resting %.0fs: %.160s", entry, rest, exc)
                last = exc
                break
            parsed = parse_json(str(reply.content))
            if parsed is not None:
                return parsed
            log.warning("Invalid JSON from %s: %.200s", entry, reply.content)
    if last is not None:
        raise QuotaExhausted(str(last)) from last
    return {}
