"""Free, local LLM generation for the RAG assistant.

The assistant retrieves grounding context from the vector store and then asks a
locally-hosted `Ollama <https://ollama.com>`_ model to write a grounded answer.
Ollama is free and runs on the user's own machine, so no paid API key is ever
required. When no LLM is reachable (Ollama not installed/running, or
``LLM_PROVIDER=template``), :func:`generate` returns ``None`` and the caller
falls back to a deterministic template summary. This keeps CI and offline use
fully functional with zero external dependencies.
"""

from __future__ import annotations

import logging

import httpx
from app.core.config import settings

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are Property Cortex, a South African property intelligence assistant. "
    "Answer the user's question using ONLY the CONTEXT provided below. "
    "The context is drawn from the platform's own property, suburb, and market "
    "data. Be concise (2-4 sentences), specific, and cite the figures you use. "
    "If the context does not contain enough information to answer, say so plainly "
    "and suggest what the user could ask instead. Never invent facts, prices, or "
    "statistics that are not in the context."
)


def _build_prompt(query: str, context: str) -> str:
    context_block = context.strip() or "(no relevant data was retrieved)"
    return (
        f"{_SYSTEM_PROMPT}\n\n" f"CONTEXT:\n{context_block}\n\n" f"QUESTION: {query}\n\n" f"ANSWER:"
    )


def generate(query: str, context: str) -> str | None:
    """Return a grounded answer from the local LLM, or ``None`` to fall back.

    Any failure (Ollama not running, timeout, HTTP error, empty response) is
    treated as "LLM unavailable" and returns ``None`` rather than raising, so
    the assistant degrades gracefully to its template summary.
    """
    provider = settings.llm_provider.lower()
    if provider == "template":
        return None
    if provider not in ("auto", "ollama"):
        logger.warning("Unknown LLM_PROVIDER %r; using template fallback", provider)
        return None
    return _ollama_generate(query, context)


def _ollama_generate(query: str, context: str) -> str | None:
    prompt = _build_prompt(query, context)
    try:
        resp = httpx.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/generate",
            json={
                "model": settings.ollama_model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.2},
            },
            timeout=settings.llm_timeout_seconds,
        )
        resp.raise_for_status()
        answer = (resp.json().get("response") or "").strip()
        return answer or None
    except Exception as exc:  # noqa: BLE001 - any failure means "fall back"
        logger.info(
            "Local LLM unavailable (%s); falling back to template summary. "
            "Install Ollama and run `ollama pull %s` to enable generative answers.",
            exc,
            settings.ollama_model,
        )
        return None


def provider_label() -> str:
    """Human-readable label for the active generation backend."""
    if settings.llm_provider.lower() == "template":
        return "template"
    return f"ollama:{settings.ollama_model}"
