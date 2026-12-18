"""Settings, read from environment variables or a local .env file.

Any OpenAI-compatible endpoint works. Three free options are preset:

    LLM_PROVIDER=gemini   Google AI Studio free tier  (GEMINI_API_KEY)
    LLM_PROVIDER=groq     Groq free tier              (GROQ_API_KEY)
    LLM_PROVIDER=ollama   a local model via Ollama    (no key)
"""

from __future__ import annotations

import os
import pathlib

from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

PRESETS = {
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "model": "gemini-3.5-flash-lite",
        "key_env": "GEMINI_API_KEY",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
        "key_env": "GROQ_API_KEY",
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "model": "qwen2.5:3b",
        "key_env": "",
    },
}


def provider_settings(provider: str | None = None, model: str | None = None) -> dict:
    """Return base_url, model and api_key for a provider (default: LLM_PROVIDER)."""
    name = (provider or os.getenv("LLM_PROVIDER", "gemini")).lower()
    if name not in PRESETS:
        raise ValueError(f"Unknown LLM_PROVIDER {name!r}; use one of {sorted(PRESETS)}")
    preset = PRESETS[name]
    key = os.getenv(preset["key_env"], "") if preset["key_env"] else "ollama"
    return {
        "provider": name,
        "base_url": os.getenv("LLM_BASE_URL", preset["base_url"]),
        "model": model or os.getenv("LLM_MODEL", preset["model"]),
        "api_key": key,
    }


CASE_PATH = ROOT / "cases" / "the_missing_oud.json"

# How many detective questions pass before two suspects talk to each other.
GOSSIP_EVERY = int(os.getenv("GOSSIP_EVERY", "3"))
# Earlier exchanges each suspect remembers word for word.
MEMORY_TURNS = 8

# ---------- the public game (app.py); the evaluation never uses these ----------

# Questions a detective may ask before the concert starts.
QUESTION_LIMIT = int(os.getenv("QUESTION_LIMIT", "20"))
# Longest question accepted, in characters.
MAX_QUESTION_CHARS = 400
# Link shown in the share text after a game.
PUBLIC_URL = (os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL")  # Render sets this itself
              or "https://github.com/randnasser1/sirr-al-balad")

# Free models tried in order: when one is overloaded or out of its daily quota, the next answers.
# Entries are "model" (LLM_PROVIDER) or "provider:model". GAME_MODELS overrides the default.
GAME_CHAINS = {
    "gemini": ["gemini-3.1-flash-lite", "gemini-3.1-flash-lite-preview", "gemini-3.5-flash-lite",
               "gemma-4-31b-it", "gemma-4-26b-a4b-it"],
    "groq": ["llama-3.3-70b-versatile"],
    "ollama": ["qwen2.5:3b"],
}


def game_models() -> list[str]:
    """The model chain the public game uses. A Groq key, if present, adds Groq as a last resort."""
    custom = os.getenv("GAME_MODELS", "").strip()
    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    chain = [m.strip() for m in custom.split(",") if m.strip()] if custom else list(GAME_CHAINS.get(provider, []))
    if provider != "groq" and os.getenv("GROQ_API_KEY"):
        chain.append("groq:llama-3.3-70b-versatile")
    return chain
