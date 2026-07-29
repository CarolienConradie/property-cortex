import logging
from typing import Any

logger = logging.getLogger(__name__)

_encoder = None


def _get_encoder():
    global _encoder
    if _encoder is not None:
        return _encoder
    try:
        from sentence_transformers import SentenceTransformer
        _encoder = SentenceTransformer("all-MiniLM-L6-v2")
        logger.info("Loaded sentence-transformers model (384-dim embeddings)")
    except ImportError:
        logger.warning(
            "sentence-transformers not installed. "
            "Falling back to lightweight hash-based embedding."
        )
        _encoder = "fallback"
    return _encoder


def embed_text(text: str) -> list[float]:
    encoder = _get_encoder()
    if encoder == "fallback":
        return _fallback_embed(text)
    return encoder.encode(text, show_progress_bar=False).tolist()


def embed_batch(texts: list[str], batch_size: int = 64) -> list[list[float]]:
    encoder = _get_encoder()
    if encoder == "fallback":
        return [_fallback_embed(t) for t in texts]
    return encoder.encode(texts, batch_size=batch_size, show_progress_bar=False).tolist()


def _fallback_embed(text: str, dim: int = 384) -> list[float]:
    import hashlib

    text = text.lower().strip()
    vec = []
    for i in range(dim):
        h = hashlib.sha256(f"{text}_{i}".encode()).hexdigest()
        val = (int(h[:8], 16) / 2**32) * 2 - 1
        vec.append(val)
    return vec
