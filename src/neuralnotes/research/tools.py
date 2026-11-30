"""Small, allow-listed retrieval tools for research workflows."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from neuralnotes.chunking import Chunk as SourceChunk
from neuralnotes.db.models import Chunk as ChunkRecord
from neuralnotes.db.retrieval import build_workspace_bm25_index
from neuralnotes.generation.models import RetrievedPassage


class ResearchSearchHit(BaseModel):
    """A ranked passage result returned by the ``search_notes`` tool."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    passage: RetrievedPassage
    score: float


def search_notes(
    session: Session,
    workspace_id: UUID,
    query: str,
    *,
    top_k: int = 5,
) -> tuple[ResearchSearchHit, ...]:
    """Search one workspace and return ranked source passages with coordinates."""
    normalized_query = query.strip()
    if not normalized_query:
        raise ValueError("query must contain at least one non-whitespace character.")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 50:
        raise ValueError("top_k must be an integer between 1 and 50.")

    index = build_workspace_bm25_index(session, workspace_id)
    return tuple(
        ResearchSearchHit(
            passage=_to_passage(hit.chunk),
            score=hit.score,
        )
        for hit in index.search(normalized_query, top_k=top_k)
    )


def read_passage(
    session: Session,
    workspace_id: UUID,
    chunk_id: str,
) -> RetrievedPassage | None:
    """Read a single passage only when its chunk belongs to this workspace."""
    normalized_chunk_id = chunk_id.strip()
    if not normalized_chunk_id:
        raise ValueError("chunk_id must not be empty.")

    record = session.scalar(
        select(ChunkRecord).where(
            ChunkRecord.workspace_id == workspace_id,
            ChunkRecord.id == normalized_chunk_id,
        )
    )
    return _to_passage(record) if record is not None else None


def _to_passage(record: ChunkRecord | SourceChunk) -> RetrievedPassage:
    return RetrievedPassage(
        chunk_id=(record.chunk_id if isinstance(record, SourceChunk) else record.id),
        document_id=record.document_id,
        text=record.text,
        page_number=record.page_number,
        start_char=record.start_char,
        end_char=record.end_char,
    )
