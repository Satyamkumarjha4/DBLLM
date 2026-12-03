"""
config/llm_config.py — Multi-Model LLM Factory with Health-Checked Fallback

Implements the model registry defined in MODELS.md.  Each pipeline persona
maps to a PRIMARY model with a FALLBACK, explicit temperature, max_tokens,
and an optional ``reasoning_effort`` (gpt-oss reasoning models only).

Health-check design (fixes the dead-fallback defect):
  • ``ChatGroq(...)`` construction never validates the model id — failures
    only surface later at ``invoke()``.  The factory therefore pings each
    model once (a tiny 1-token call) and caches the outcome per process.
  • If the primary model is unhealthy (404 unknown model, terms not accepted,
    auth/quota errors), the factory logs a ``fallback_engaged`` warning and
    returns a client for the FALLBACK model instead.
  • If both models are unhealthy, ``RuntimeError`` is raised.

Langfuse callbacks are attached to every returned client via
``get_langfuse_handler()`` when credentials are present.

Model registry (source of truth: MODELS.md):
  • guardrail → openai/gpt-oss-20b           (fallback: openai/gpt-oss-safeguard-20b)
  • planner   → qwen/qwen3.8-27b             (fallback: openai/gpt-oss-120b)
  • analyst   → openai/gpt-oss-120b          (fallback: qwen/qwen3.8-27b)
  • speaker   → openai/gpt-oss-20b           (fallback: openai/gpt-oss-120b)
  • init      → openai/gpt-oss-20b           (fallback: openai/gpt-oss-120b)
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
    reasoning_effort: Optional[str] = None  # only honoured by gpt-oss models


_REGISTRY: dict[str, _ModelSpec] = {
    "guardrail": _ModelSpec(
        primary="openai/gpt-oss-20b",
        fallback="openai/gpt-oss-safeguard-20b",
        temperature=0.0,
        # gpt-oss is a reasoning model: the label alone is a handful of tokens,
        # but reasoning traces can consume a 50-token budget before any output
        # is emitted — hence the headroom plus a low reasoning effort.
        max_tokens=300,
        reasoning_effort="low",
    ),
    "planner": _ModelSpec(
        primary="qwen/qwen3.8-27b",
        fallback="openai/gpt-oss-120b",
        temperature=0.4,
        max_tokens=2048,
    ),
    "analyst": _ModelSpec(
        primary="openai/gpt-oss-120b",
        fallback="qwen/qwen3.8-27b",
        temperature=0.1,
        max_tokens=1024,
    ),
    "speaker": _ModelSpec(
        primary="openai/gpt-oss-20b",
        fallback="openai/gpt-oss-120b",
        temperature=0.7,
        max_tokens=1024,
        reasoning_effort="low",
    ),
    "init": _ModelSpec(
        primary="openai/gpt-oss-20b",
        fallback="openai/gpt-oss-120b",
        temperature=0.2,
        max_tokens=1024,
        reasoning_effort="low",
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
    reasoning_effort: Optional[str] = None,
) -> ChatGroq:
    """Construct a ChatGroq client with the given parameters.

    ``reasoning_effort`` is only passed through when set — non-gpt-oss
    models reject the kwarg.
    """
    kwargs: dict = {
        "model": model_name,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "api_key": os.getenv("GROQ_API_KEY"),
        "callbacks": callbacks if callbacks else None,
    }
    if reasoning_effort is not None:
        kwargs["reasoning_effort"] = reasoning_effort
    return ChatGroq(**kwargs)


# ─────────────────────────────────────────────────────────────────────────────
# Health check — one cached ping per model per process
# ─────────────────────────────────────────────────────────────────────────────
_HEALTH_CACHE: dict[str, bool] = {}

_HEALTH_PING_PROMPT: str = "ping"


def _model_is_healthy(model_name: str) -> bool:
    """Return True if the model accepts a minimal live request.

    Sends a tiny 1-token ping via a throwaway client and caches the
    outcome in ``_HEALTH_CACHE`` so each model is checked at most once
    per process — steady-state queries pay no extra latency.

    Catches the failure modes that construction misses: unknown model id
    (404), unaccepted model terms (400), and auth/quota errors.
    """
    if model_name in _HEALTH_CACHE:
        return _HEALTH_CACHE[model_name]

    healthy: bool = False
    try:
        probe_client = _build_client(
            model_name,
            temperature=0.0,
            max_tokens=1,
            callbacks=[],
        )
        probe_client.invoke(_HEALTH_PING_PROMPT)
        healthy = True
    except Exception as exc:
        logger.warning(
            "Health check FAILED for model '%s': %s — it will be skipped "
            "in favour of a fallback where one is configured.",
            model_name,
            exc,
        )

    _HEALTH_CACHE[model_name] = healthy
    return healthy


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
    2. Health-checks the PRIMARY model (cached ping — see ``_model_is_healthy``).
    3. If unhealthy, logs a ``fallback_engaged`` warning and uses the FALLBACK.
    4. If both are unhealthy, raises ``RuntimeError``.
    5. Langfuse ``CallbackHandler`` is attached when credentials are present.
    6. Temperature / max_tokens overrides are honoured (for ad-hoc use).

    Args:
        persona:     Pipeline role — guardrail, planner, analyst, speaker, init.
        temperature: Override the registry default temperature.
        max_tokens:  Override the registry default max_tokens.

    Returns:
        A ready-to-invoke ``ChatGroq`` instance.

    Raises:
        RuntimeError: If both primary AND fallback models fail the health check.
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

# ── Choose the first HEALTHY model: primary, then fallback ──
    model_name: str
    fallback_engaged: bool = False
    if _model_is_healthy(spec.primary):
        model_name = spec.primary
    elif _model_is_healthy(spec.fallback):
        model_name = spec.fallback
        fallback_engaged = True
        logger.warning(
            "fallback_engaged: persona='%s' primary='%s' is unhealthy — "
            "using fallback model '%s'.",
            persona,
            spec.primary,
            spec.fallback,
        )
    else:
        raise RuntimeError(
            f"Both primary ('{spec.primary}') and fallback ('{spec.fallback}') "
            f"models failed their health check for persona '{persona}'. "
            "Check GROQ_API_KEY, model availability, and terms acceptance."
        )

    client = _build_client(
        model_name,
        resolved_temp,
        resolved_tokens,
        callbacks,
        reasoning_effort=spec.reasoning_effort,
    )
    logger.debug(
        "LLM client created — persona=%s, model=%s, temp=%.1f, max_tokens=%d",
        persona,
        model_name,
        resolved_temp,
        resolved_tokens,
    )
    return client, fallback_engaged
