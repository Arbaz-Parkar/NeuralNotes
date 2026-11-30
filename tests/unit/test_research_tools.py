"""Tests for workspace-scoped tools used by the research agent."""

from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from neuralnotes.db import Base, Document, Workspace
from neuralnotes.db import Chunk as ChunkRecord
from neuralnotes.research.tools import read_passage, search_notes


def _add_chunk(
    session: Session,
    *,
    workspace_id,
    document_id: str,
    chunk_id: str,
    text: str,
) -> None:
    session.add(
        Document(
            workspace_id=workspace_id,
            id=document_id,
            source_hash=chunk_id,
            mime_type="text/plain",
            status="ready",
        )
    )
    session.flush()
    session.add(
        ChunkRecord(
            workspace_id=workspace_id,
            document_id=document_id,
            id=chunk_id,
            text=text,
            page_number=2,
            chunk_index=0,
            start_char=10,
            end_char=10 + len(text),
            token_count=len(text.split()),
            strategy="fixed_size",
            section_path=[],
            embedding_model="test-model",
            embedding=[0.0] * 384,
        )
    )


@pytest.fixture
def tool_database():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    workspace_id = uuid4()
    other_workspace_id = uuid4()
    with Session(engine) as session, session.begin():
        session.add_all(
            (
                Workspace(id=workspace_id, name="Research"),
                Workspace(id=other_workspace_id, name="Other"),
            )
        )
        _add_chunk(
            session,
            workspace_id=workspace_id,
            document_id="paper-a",
            chunk_id="a" * 64,
            text="Dense passage retrieval encodes questions and passages.",
        )
        _add_chunk(
            session,
            workspace_id=other_workspace_id,
            document_id="paper-b",
            chunk_id="b" * 64,
            text="Dense passage retrieval from another workspace.",
        )
    try:
        yield engine, workspace_id, other_workspace_id
    finally:
        engine.dispose()


def test_search_notes_returns_ranked_source_passages_in_workspace(tool_database):
    engine, workspace_id, _ = tool_database
    with Session(engine) as session:
        hits = search_notes(session, workspace_id, "dense passage retrieval")

    assert len(hits) == 1
    assert hits[0].passage.chunk_id == "a" * 64
    assert hits[0].passage.document_id == "paper-a"
    assert hits[0].passage.page_number == 2
    assert hits[0].passage.start_char == 10
    assert hits[0].score > 0


def test_read_passage_is_workspace_scoped(tool_database):
    engine, workspace_id, other_workspace_id = tool_database
    with Session(engine) as session:
        passage = read_passage(session, workspace_id, "a" * 64)
        inaccessible = read_passage(session, workspace_id, "b" * 64)
        other_passage = read_passage(session, other_workspace_id, "b" * 64)

    assert passage is not None and passage.document_id == "paper-a"
    assert inaccessible is None
    assert other_passage is not None and other_passage.document_id == "paper-b"


@pytest.mark.parametrize("query", ["", "  \t"])
def test_search_notes_rejects_blank_query(tool_database, query: str):
    engine, workspace_id, _ = tool_database
    with Session(engine) as session, pytest.raises(ValueError, match="query"):
        search_notes(session, workspace_id, query)


@pytest.mark.parametrize("top_k", [0, 51, True, 1.5])
def test_search_notes_rejects_invalid_top_k(tool_database, top_k):
    engine, workspace_id, _ = tool_database
    with Session(engine) as session, pytest.raises(ValueError, match="top_k"):
        search_notes(session, workspace_id, "dense retrieval", top_k=top_k)


def test_read_passage_rejects_blank_chunk_id(tool_database):
    engine, workspace_id, _ = tool_database
    with Session(engine) as session, pytest.raises(ValueError, match="chunk_id"):
        read_passage(session, workspace_id, "  ")
