"""Convert document_embeddings.embedding to pgvector + HNSW index

Revision ID: 012
Revises: 011
Create Date: 2026-08-02

Moves the RAG embedding column from a plain ``double precision[]`` to a typed
``vector(384)`` and adds an HNSW cosine index, so similarity search uses a
real ANN index instead of a per-row array-to-vector cast.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "012"
down_revision: str | None = "011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMBEDDING_DIM = 384


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # Existing rows are float8[]; cast them into the typed vector column in place.
    op.execute(
        f"ALTER TABLE document_embeddings "
        f"ALTER COLUMN embedding TYPE vector({EMBEDDING_DIM}) "
        f"USING embedding::vector({EMBEDDING_DIM})"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_doc_embeddings_hnsw "
        "ON document_embeddings USING hnsw (embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_doc_embeddings_hnsw")
    op.execute(
        "ALTER TABLE document_embeddings "
        "ALTER COLUMN embedding TYPE double precision[] "
        "USING embedding::real[]::double precision[]"
    )
