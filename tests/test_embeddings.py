from app.infrastructure.rag.embeddings import _fallback_embed, embed_text


def test_fallback_embed_returns_list():
    vec = _fallback_embed("test text")
    assert isinstance(vec, list)
    assert len(vec) == 384
    assert all(isinstance(v, float) for v in vec)


def test_fallback_embed_deterministic():
    v1 = _fallback_embed("same text")
    v2 = _fallback_embed("same text")
    assert v1 == v2


def test_fallback_embed_different_inputs():
    v1 = _fallback_embed("hello world")
    v2 = _fallback_embed("goodbye world")
    assert v1 != v2


def test_fallback_embed_values_in_range():
    vec = _fallback_embed("test")
    assert all(-1.0 <= v <= 1.0 for v in vec)


def test_embed_text_fallback():
    vec = embed_text("test query")
    assert len(vec) == 384


def test_embed_text_empty():
    vec = embed_text("")
    assert len(vec) == 384


def test_embed_text_deterministic():
    v1 = embed_text("consistent")
    v2 = embed_text("consistent")
    assert v1 == v2
