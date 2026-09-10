import logging
from typing import Any

from app.infrastructure.rag import llm, vector_store
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# A "market" class used to sit alongside these, routing repo-rate, CPI and
# inflation questions to source_type="market" — which then filtered retrieval
# down to documents that no longer exist, because migration 018 dropped
# `economic_indicators`. Classifying a query into a corpus that is never indexed
# guarantees "No relevant information found", which is worse than not
# classifying it at all.
QUERY_CLASSIFIERS: dict[str, list[str]] = {
    "property": [
        "property",
        "house",
        "apartment",
        "stand",
        "erf",
        "bedroom",
        "bathroom",
        "floor area",
        "erf size",
        "market value",
    ],
    "suburb": [
        "suburb",
        "neighbourhood",
        "area",
        "walk score",
        "crime",
        "school",
        "amenity",
        "population",
        "income",
    ],
}


def _classify_query(query: str) -> str | None:
    q = query.lower()
    for source_type, keywords in QUERY_CLASSIFIERS.items():
        for kw in keywords:
            if kw in q:
                return source_type
    return None


def query_assistant(
    db: Session,
    query: str,
    top_k: int = 5,
) -> dict[str, Any]:
    source_type = _classify_query(query)
    results = vector_store.search_similar(
        db,
        query=query,
        top_k=top_k,
        source_type=source_type,
    )

    template_summary = _generate_summary(query, results)

    # Real RAG: ground a free, local LLM on the retrieved context. Falls back to
    # the deterministic template summary whenever no LLM is reachable.
    generated_by = "template"
    summary = template_summary
    if results:
        context = _results_to_context(results)
        answer = llm.generate(query, context)
        if answer:
            summary = answer
            generated_by = llm.provider_label()

    return {
        "query": query,
        "classified_as": source_type or "general",
        "results_count": len(results),
        "results": results,
        "summary": summary,
        "generated_by": generated_by,
    }


def _results_to_context(results: list[dict]) -> str:
    return "\n\n".join(f"[{r['source_type']}] {r['content']}" for r in results)


def _generate_summary(query: str, results: list[dict]) -> str:
    if not results:
        return "No relevant information found. Try refining your query."

    if any(kw in query.lower() for kw in ["suburb", "area", "neighbourhood"]):
        suburb_results = [r for r in results if r["source_type"] == "suburb"]
        if suburb_results:
            best = suburb_results[0]
            meta = best.get("metadata", {})
            parts = [f"{meta.get('name', 'This suburb')}"]
            pop = meta.get("population")
            if pop:
                parts.append(f"has a population of approximately {int(pop):,}")
            return ". ".join(parts) + "."

    if any(
        kw in query.lower()
        for kw in ["property", "properties", "house", "value", "values", "price"]
    ):
        prop_results = [r for r in results if r["source_type"] == "property"]
        if prop_results:
            return f"Found {len(prop_results)} matching properties. The best match: {prop_results[0]['content']}"

    return f"Found {len(results)} relevant results. Top match: {results[0]['content']}"


def get_context_for_prompt(
    db: Session,
    query: str,
    top_k: int = 10,
) -> str:
    results = vector_store.search_similar(db, query=query, top_k=top_k)
    if not results:
        return ""

    return _results_to_context(results)
