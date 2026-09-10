import json
import logging
from typing import Any

from app.infrastructure.db.models.rag import DocumentEmbedding
from app.infrastructure.rag.embeddings import embed_batch, embed_text
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def index_properties(db: Session, limit: int = 10000) -> int:
    sql = text(
        """
        SELECT
            p.id::text,
            p.property_type,
            p.erf_size_sq_m,
            p.floor_area_sq_m,
            p.bedrooms,
            p.bathrooms,
            p.year_built,
            p.has_pool,
            p.has_security,
            p.has_solar,
            p.sg_code_21,
            p.postcode,
            pv.market_value,
            -- Region lives in a different column per country: South African rows
            -- carry one source per municipality, UK rows share a Price Paid
            -- vintage and carry their district in the valuation category.
            CASE
                WHEN pv.source LIKE 'valuation_roll_%'
                    THEN replace(pv.source, 'valuation_roll_', '')
                ELSE lower(pv.category)
            END AS region_name
        FROM properties p
        LEFT JOIN property_valuations pv ON pv.property_id = p.id
        ORDER BY p.id
        LIMIT :lim
    """
    )
    rows = db.execute(sql, {"lim": limit}).mappings().all()
    logger.info(f"Indexing {len(rows)} properties for RAG...")

    documents = []
    for row in rows:
        parts = [
            f"Property at SG code {row['sg_code_21']}",
            f"Type: {row['property_type'] or 'unknown'}",
            f"In {row['region_name'] or 'unknown'}"
            + (f", {row['postcode']}" if row["postcode"] else ""),
        ]
        if row["bedrooms"]:
            parts.append(f"{row['bedrooms']} bedrooms")
        if row["bathrooms"]:
            parts.append(f"{row['bathrooms']} bathrooms")
        if row["erf_size_sq_m"]:
            parts.append(f"Erf size: {float(row['erf_size_sq_m']):.0f} sqm")
        if row["floor_area_sq_m"]:
            parts.append(f"Floor area: {float(row['floor_area_sq_m']):.0f} sqm")
        if row["year_built"]:
            parts.append(f"Built: {row['year_built']}")
        if row["has_pool"]:
            parts.append("Has pool")
        if row["has_security"]:
            parts.append("Has security")
        if row["has_solar"]:
            parts.append("Has solar")
        if row["market_value"]:
            parts.append(f"Valuation: R{float(row['market_value']):,.0f}")

        documents.append(
            {
                "source_type": "property",
                "source_id": row["id"],
                "content": ". ".join(parts),
                "metadata_json": json.dumps(
                    {
                        "sg_code": row["sg_code_21"],
                        "property_type": row["property_type"],
                        "region": row["region_name"],
                        "market_value": float(row["market_value"]) if row["market_value"] else None,
                    }
                ),
            }
        )

    return _store_embeddings(db, documents)


# `index_market_data` lived here and selected from `economic_indicators`, which
# migration 018 dropped along with the other seventeen tables nothing ever wrote
# to. It was called unconditionally by POST /assistant/index, so every reindex
# raised UndefinedTable and rolled the property embeddings back with it. The
# corpus is properties; there is no market corpus to index.


def _store_embeddings(db: Session, documents: list[dict]) -> int:
    texts = [d["content"] for d in documents]
    embeddings = embed_batch(texts)

    count = 0
    for doc, emb in zip(documents, embeddings, strict=False):
        existing = (
            db.query(DocumentEmbedding)
            .filter(
                DocumentEmbedding.source_type == doc["source_type"],
                DocumentEmbedding.source_id == doc["source_id"],
            )
            .first()
        )

        if existing:
            existing.content = doc["content"]
            existing.embedding = emb
            if doc.get("metadata_json"):
                existing.metadata_json = doc["metadata_json"]
        else:
            record = DocumentEmbedding(
                source_type=doc["source_type"],
                source_id=doc["source_id"],
                content=doc["content"],
                embedding=emb,
                metadata_json=doc.get("metadata_json"),
            )
            db.add(record)
        count += 1

        if count % 200 == 0:
            db.flush()

    db.commit()
    logger.info(f"Stored {count} document embeddings")
    return count


def search_similar(
    db: Session,
    query: str,
    top_k: int = 10,
    source_type: str | None = None,
) -> list[dict[str, Any]]:
    query_emb = embed_text(query)

    # pgvector's cosine_distance binds the query as a real vector and lets the
    # planner use the HNSW index; smaller distance = more similar.
    distance = DocumentEmbedding.embedding.cosine_distance(query_emb)

    stmt = db.query(
        DocumentEmbedding.id,
        DocumentEmbedding.source_type,
        DocumentEmbedding.source_id,
        DocumentEmbedding.content,
        DocumentEmbedding.metadata_json,
        (1 - distance).label("similarity"),
    ).filter(DocumentEmbedding.embedding.isnot(None))

    if source_type:
        stmt = stmt.filter(DocumentEmbedding.source_type == source_type)

    results = stmt.order_by(distance).limit(top_k).all()

    return [
        {
            "id": str(r.id),
            "source_type": r.source_type,
            "source_id": r.source_id,
            "content": r.content,
            "metadata": json.loads(r.metadata_json) if r.metadata_json else {},
            "similarity": round(float(r.similarity), 4),
        }
        for r in results
    ]


def delete_all(db: Session) -> int:
    count = db.query(DocumentEmbedding).delete()
    db.commit()
    logger.info(f"Deleted {count} document embeddings")
    return count
