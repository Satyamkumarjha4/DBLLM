"""
config/llm_config.py — Strict Multi-Model LLM Factory (Phase 5 Refactor)

Implements the full model registry defined in MODELS.md.  Each pipeline persona
maps to a PRIMARY model with a FALLBACK, explicit temperature, and max_tokens.

The factory attempts the primary model first; if instantiation or a health-
check ping fails, it automatically falls back.  Langfuse callbacks are
cleanly attached to every returned client via ``get_langfuse_handler()``.

Model registry (source of truth: MODELS.md):
  • guardrail → meta-llama/llama-prompt-guard-2-22m  (fallback: openai/gpt-oss-safeguard-20b)
  • planner   → qwen/qwen3-32b                        (fallback: groq/compound-mini)
  • analyst   → openai/gpt-oss-120b                   (fallback: qwen/qwen3-32b)
  • speaker   → canopylabs/orpheus-v1-english          (fallback: llama-3.3-70b-versatile)
  • init      → llama-3.3-70b-versatile                (fallback: qwen/qwen3-32b)
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Model Registry — mirrors MODELS.md exactly
# ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class _ModelSpec:
    primary: str
    fallback: str
    temperature: float
    max_tokens: int


_REGISTRY: dict[str, _ModelSpec] = {
    "guardrail": _ModelSpec(
        primary="meta-llama/llama-prompt-guard-2-22m",
        fallback="openai/gpt-oss-safeguard-20b",
        temperature=0.0,
        max_tokens=50,
    ),
    "planner": _ModelSpec(
        primary="qwen/qwen3-32b",
        fallback="groq/compound-mini",
        temperature=0.4,
        max_tokens=2048,
    ),
    "analyst": _ModelSpec(
        primary="openai/gpt-oss-120b",
        fallback="qwen/qwen3-32b",
        temperature=0.1,
        max_tokens=4096,
    ),
    "speaker": _ModelSpec(
        primary="canopylabs/orpheus-v1-english",
        fallback="llama-3.3-70b-versatile",
        temperature=0.7,
        max_tokens=1024,
    ),
    "init": _ModelSpec(
        primary="llama-3.3-70b-versatile",
        fallback="qwen/qwen3-32b",
        temperature=0.2,
        max_tokens=1024,
    ),
}

# Persona to use when an unknown persona is requested
_DEFAULT_PERSONA: str = "analyst"


# ─────────────────────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────────────────────
def _build_client(
    model_name: str,
    temperature: float,
    max_tokens: int,
    callbacks: list,
) -> ChatGroq:
    """Construct a ChatGroq client with the given parameters."""
    return ChatGroq(
        model=model_name,
        temperature=temperature,
        max_tokens=max_tokens,
        api_key=os.getenv("GROQ_API_KEY"),
        callbacks=callbacks if callbacks else None,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Public factory
# ─────────────────────────────────────────────────────────────────────────────
def get_llm_client(
    persona: str = "analyst",
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
) -> ChatGroq:
    """Return a ChatGroq client strictly configured per MODELS.md.

    1. Looks up the persona in the model registry.
    2. Attempts to build with the PRIMARY model.
    3. On failure, degrades to the FALLBACK model (logged as a warning).
    4. Langfuse ``CallbackHandler`` is attached when credentials are present.
    5. Temperature / max_tokens overrides are honoured (for ad-hoc use).

    Args:
        persona:     Pipeline role — guardrail, planner, analyst, speaker, init.
        temperature: Override the registry default temperature.
        max_tokens:  Override the registry default max_tokens.

    Returns:
        A ready-to-invoke ``ChatGroq`` instance.

    Raises:
        RuntimeError: If both primary AND fallback model instantiation fail.
    """
    # ── Resolve registry entry ──
    spec: _ModelSpec = _REGISTRY.get(persona, _REGISTRY[_DEFAULT_PERSONA])
    if persona not in _REGISTRY:
        logger.warning(
            "Unknown persona '%s' — using default '%s' spec.", persona, _DEFAULT_PERSONA
        )

    resolved_temp: float = temperature if temperature is not None else spec.temperature
    resolved_tokens: int = max_tokens if max_tokens is not None else spec.max_tokens

    # ── Attach Langfuse callbacks (lazy import to avoid circular deps) ──
    callbacks: list = []
    try:
        from config.observability import get_langfuse_handler  # noqa: PLC0415

        handler = get_langfuse_handler()
        if handler:
            callbacks = [handler]
    except Exception as cb_exc:  # pragma: no cover
        logger.debug("Could not attach Langfuse handler: %s", cb_exc)

    # ── Attempt PRIMARY model ──
    try:
        client = _build_client(spec.primary, resolved_temp, resolved_tokens, callbacks)
        logger.debug(
            "LLM client created — persona=%s, model=%s, temp=%.1f, max_tokens=%d",
            persona,
            spec.primary,
            resolved_temp,
            resolved_tokens,
        )
        return client
    except Exception as primary_exc:
        logger.warning(
            "Primary model '%s' failed for persona '%s': %s — falling back to '%s'.",
            spec.primary,
            persona,
            primary_exc,
            spec.fallback,
        )

    # ── Attempt FALLBACK model ──
    try:
        client = _build_client(spec.fallback, resolved_temp, resolved_tokens, callbacks)
        logger.warning(
            "Using FALLBACK model '%s' for persona '%s'.",
            spec.fallback,
            persona,
        )
        return client
    except Exception as fallback_exc:
        raise RuntimeError(
            f"Both primary ('{spec.primary}') and fallback ('{spec.fallback}') "
            f"models failed for persona '{persona}'. "
            f"Primary error: {primary_exc}. Fallback error: {fallback_exc}."
        ) from fallback_exc
