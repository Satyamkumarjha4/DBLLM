"""
config/observability.py — Langfuse Observability (v3 SDK)

Provides:
  • ``init_langfuse()``      — One-time Langfuse singleton initializer (call at startup).
  • ``get_langfuse_handler()`` — Returns a ``CallbackHandler`` for LangChain/LangGraph
                                 tracing, or ``None`` when credentials are missing.
  • ``get_langfuse_client()``  — Returns the Langfuse singleton client, or ``None``.

Best practices applied from the Langfuse skill (github.com/langfuse/skills):
  ✓ Import from ``langfuse.langchain`` (v3+ import path)
  ✓ Singleton pattern via ``Langfuse()`` + ``get_client()``
  ✓ Environment variables loaded BEFORE Langfuse import
  ✓ CallbackHandler has no constructor args (v3 API)
  ✓ Graceful fallback when credentials are missing
"""

import logging
import os

from dotenv import load_dotenv

# Load .env BEFORE any Langfuse import — critical per Langfuse skill docs
load_dotenv()

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────
# Module-level flag to track initialization state
# ─────────────────────────────────────────────────────────────────────
_langfuse_initialized: bool = False


def init_langfuse() -> bool:
    """Initialize the Langfuse singleton client.

    Must be called **once** at application startup (e.g. in ``main.py``)
    before any ``get_langfuse_handler()`` calls.

    Uses environment variables:
      • LANGFUSE_PUBLIC_KEY
      • LANGFUSE_SECRET_KEY
      • LANGFUSE_BASE_URL  (defaults to https://us.cloud.langfuse.com)

    Returns:
        True if initialization succeeded, False otherwise.
    """
    global _langfuse_initialized  # noqa: PLW0603

    public_key: str | None = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key: str | None = os.getenv("LANGFUSE_SECRET_KEY")
    host: str = os.getenv("LANGFUSE_BASE_URL", "https://us.cloud.langfuse.com")

    if not public_key or not secret_key:
        logger.warning(
            "Langfuse credentials not found — tracing disabled. "
            "Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY to enable."
        )
        _langfuse_initialized = False
        return False

    try:
        from langfuse import Langfuse  # type: ignore[import-untyped]

        # Initialize the singleton — subsequent get_client() calls reuse this
        Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=host,
        )
        _langfuse_initialized = True
        logger.info("Langfuse initialized successfully (host=%s).", host)
        return True
    except Exception as exc:
        logger.warning("Failed to initialize Langfuse: %s", exc)
        _langfuse_initialized = False
        return False


def get_langfuse_client():
    """Return the Langfuse singleton client, or ``None`` if not initialized.

    Uses ``get_client()`` from the Langfuse v3 SDK which returns
    the singleton created by ``init_langfuse()``.
    """
    if not _langfuse_initialized:
        return None

    try:
        from langfuse import get_client  # type: ignore[import-untyped]
        return get_client()
    except Exception as exc:
        logger.warning("Failed to get Langfuse client: %s", exc)
        return None


def get_langfuse_handler():
    """Return a Langfuse ``CallbackHandler`` for LangChain/LangGraph tracing.

    In Langfuse v3 the handler takes NO constructor arguments — it
    automatically uses the singleton client initialized by ``init_langfuse()``.

    Returns:
        A ``CallbackHandler`` instance ready to be passed via
        ``config={"callbacks": [handler]}``, or ``None``.
    """
    if not _langfuse_initialized:
        return None

    try:
        from langfuse.langchain import CallbackHandler  # type: ignore[import-untyped]

        handler = CallbackHandler()
        return handler
    except Exception as exc:
        logger.warning("Failed to create Langfuse CallbackHandler: %s", exc)
        return None
