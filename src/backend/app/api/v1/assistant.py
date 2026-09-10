from app.api.v1.auth.dependencies import require_superuser, require_user
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.auth import User
from app.infrastructure.rag import vector_store
from app.infrastructure.rag.assistant import get_context_for_prompt, query_assistant
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

router = APIRouter()


class AssistantQuery(BaseModel):
    # Bounded to match the GET route, which has always carried ge=1, le=50. The
    # POST body carried neither, so top_k was an unauthenticated-cost dial on an
    # endpoint that runs a vector search and then feeds every hit to an LLM.
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(5, ge=1, le=50)


class AssistantResponse(BaseModel):
    query: str
    classified_as: str
    results_count: int
    summary: str
    results: list[dict]
    generated_by: str = "template"


@router.post("/ask", response_model=AssistantResponse)
async def ask_assistant(
    body: AssistantQuery,
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    return query_assistant(db, query=body.query, top_k=body.top_k)


@router.get("/ask")
async def ask_assistant_get(
    q: str = Query(..., description="Natural language question"),
    top_k: int = Query(5, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    return query_assistant(db, query=q, top_k=top_k)


@router.get("/context")
async def get_context(
    q: str = Query(..., description="Question to build context for"),
    top_k: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    context = get_context_for_prompt(db, query=q, top_k=top_k)
    return {"query": q, "context": context, "length": len(context)}


@router.post("/index")
async def trigger_indexing(
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    total = vector_store.index_properties(db)
    return {"status": "indexed", "total_documents": total}


@router.delete("/index")
async def clear_index(
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    count = vector_store.delete_all(db)
    return {"status": "cleared", "deleted": count}
