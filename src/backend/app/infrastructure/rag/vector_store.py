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
            s.name AS suburb_name,
            m.name AS municipality_name,
            pv.market_value
        FROM properties p
        LEFT JOIN suburbs s ON s.code = p.suburb_code
        LEFT JOIN municipalities m ON m.code = s.municipality_code
        LEFT JOIN property_valuations pv ON pv.property_id = p.id AND pv.source LIKE 'valuation_roll%'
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
            f"In {row['suburb_name'] or 'unknown'}, {row['municipality_name'] or 'unknown'}",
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
                        "suburb": row["suburb_name"],
                        "market_value": float(row["market_value"]) if row["market_value"] else None,
                    }
                ),
            }
        )

    return _store_embeddings(db, documents)


def index_suburbs(db: Session) -> int:
    sql = text(
        """
        SELECT
            s.code,
            s.name,
            s.population,
            s.avg_income,
            s.walk_score,
            s.transit_score,
            s.crime_index,
            m.name AS municipality_name,
            p.name AS province_name
        FROM suburbs s
        LEFT JOIN municipalities m ON m.code = s.municipality_code
        LEFT JOIN provinces p ON p.code = s.province_code
    """
    )
    rows = db.execute(sql).mappings().all()
    logger.info(f"Indexing {len(rows)} suburbs for RAG...")

    documents = []
    for row in rows:
        parts = [
            f"Suburb: {row['name']}",
            f"Municipality: {row['municipality_name'] or 'unknown'}",
            f"Province: {row['province_name'] or 'unknown'}",
        ]
        if row["population"]:
            parts.append(f"Population: {row['population']:,}")
        if row["avg_income"]:
            parts.append(f"Average income: R{float(row['avg_income']):,.0f}")
        if row["walk_score"] is not None:
            parts.append(f"Walk score: {float(row['walk_score']):.0f}/100")
        if row["transit_score"] is not None:
            parts.append(f"Transit score: {float(row['transit_score']):.0f}/100")
        if row["crime_index"] is not None:
            parts.append(f"Crime index: {float(row['crime_index']):.1f}")

        documents.append(
            {
                "source_type": "suburb",
                "source_id": row["code"],
                "content": ". ".join(parts),
                "metadata_json": json.dumps(
                    {
                        "name": row["name"],
                        "municipality": row["municipality_name"],
                        "population": row["population"],
                    }
                ),
            }
        )

    return _store_embeddings(db, documents)


def index_market_data(db: Session) -> int:
    sql = text(
        """
        SELECT
            ei.indicator_name,
            ei.indicator_code,
            ei.value,
            ei.date,
            eo.label AS latest_value
        FROM economic_indicators ei
        LEFT JOIN LATERAL (
            SELECT value AS label
            FROM economic_indicators ei2
            WHERE ei2.indicator_code = ei.indicator_code
            ORDER BY ei2.date DESC
            LIMIT 1
        ) eo ON true
        ORDER BY ei.indicator_code, ei.date DESC
    """
    )
    rows = db.execute(sql).mappings().all()
    logger.info(f"Indexing {len(rows)} market data points for RAG...")

    seen = set()
    documents = []
    for row in rows:
        if row["indicator_code"] in seen:
            continue
        seen.add(row["indicator_code"])
        documents.append(
            {
                "source_type": "market",
                "source_id": row["indicator_code"],
                "content": f"{row['indicator_name']}: {float(row['value']):.2f} as of {row['date']}",
                "metadata_json": json.dumps(
                    {
                        "indicator": row["indicator_name"],
                        "value": float(row["value"]),
                        "date": str(row["date"]),
                    }
                ),
            }
        )

    return _store_embeddings(db, documents)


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

    results = (
        db.execute(
            text(
                f"""
            SELECT
                id,
                source_type,
                source_id,
                content,
                metadata_json,
                1 - (embedding::vector <=> (:query)::vector) AS similarity
            FROM document_embeddings
            WHERE embedding IS NOT NULL
            {"AND source_type = :st" if source_type else ""}
            ORDER BY embedding::vector <=> (:query2)::vector
            LIMIT :top_k
        """
            ),
            (
                {
                    "query": query_emb,
                    "query2": query_emb,
                    "top_k": top_k,
                    "st": source_type,
                }
                if source_type
                else {
                    "query": query_emb,
                    "query2": query_emb,
                    "top_k": top_k,
                }
            ),
        )
        .mappings()
        .all()
    )

    return [
        {
            "id": str(r["id"]),
            "source_type": r["source_type"],
            "source_id": r["source_id"],
            "content": r["content"],
            "metadata": json.loads(r["metadata_json"]) if r["metadata_json"] else {},
            "similarity": round(float(r["similarity"]), 4),
        }
        for r in results
    ]


def delete_all(db: Session) -> int:
    count = db.query(DocumentEmbedding).delete()
    db.commit()
    logger.info(f"Deleted {count} document embeddings")
    return count
