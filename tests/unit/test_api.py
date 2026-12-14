"""Tests for the HTTP API."""

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from neuralnotes.api import app, get_db_session
from neuralnotes.db import Base, Document, Workspace
from neuralnotes.db import Chunk as ChunkRecord
from neuralnotes.generation.budget import GenerationBudgetExceeded
from neuralnotes.generation.models import (
    AnswerClaim,
    CitedClaim,
    DraftAnswer,
    GroundedAnswer,
    RetrievedPassage,
)
from neuralnotes.generation.ollama import OllamaGenerationError


def test_health_endpoint_returns_ok() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_search_endpoint_returns_only_requested_workspace_results(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "search.sqlite3"
    engine = create_engine(f"sqlite+pysqlite:///{database_path.as_posix()}")
    Base.metadata.create_all(engine)
    first_workspace_id = uuid4()
    second_workspace_id = uuid4()

    try:
        with Session(engine) as session, session.begin():
            session.add_all(
                (
                    Workspace(id=first_workspace_id, name="First"),
                    Workspace(id=second_workspace_id, name="Second"),
                )
            )
            _add_search_chunk(
                session,
                workspace_id=first_workspace_id,
                document_id="retrieval-paper",
                chunk_id="a" * 64,
                text="Dense passage retrieval finds evidence.",
            )
            _add_search_chunk(
                session,
                workspace_id=second_workspace_id,
                document_id="biology-paper",
                chunk_id="b" * 64,
                text="Biology evidence discusses cells.",
            )

        def override_session():
            with Session(engine) as session:
                yield session

        app.dependency_overrides[get_db_session] = override_session
        with TestClient(app) as client:
            payload = {
                "workspace_id": str(first_workspace_id),
                "query": "evidence",
                "top_k": 3,
            }
            response = client.post("/v1/search", json=payload)
            result_score = response.json()["results"][0]["score"]
            threshold_response = client.post(
                "/v1/search", json={**payload, "min_score": result_score}
            )
            abstained_response = client.post(
                "/v1/search", json={**payload, "min_score": result_score + 1.0}
            )

        assert response.status_code == 200
        results = response.json()["results"]
        assert len(results) == 1
        assert results[0]["chunk_id"] == "a" * 64
        assert results[0]["document_id"] == "retrieval-paper"
        assert results[0]["text"] == "Dense passage retrieval finds evidence."
        assert results[0]["page_number"] == 1
        assert results[0]["start_char"] == 0
        assert results[0]["end_char"] == len("Dense passage retrieval finds evidence.")
        assert results[0]["score"] > 0
        assert response.json()["abstained"] is False
        assert response.json()["min_score"] is None
        assert threshold_response.status_code == 200
        assert len(threshold_response.json()["results"]) == 1
        assert threshold_response.json()["abstained"] is False
        assert threshold_response.json()["min_score"] == result_score
        assert abstained_response.status_code == 200
        assert abstained_response.json()["results"] == []
        assert abstained_response.json()["abstained"] is True
        assert abstained_response.json()["min_score"] == result_score + 1.0
    finally:
        app.dependency_overrides.pop(get_db_session, None)
        engine.dispose()


def test_search_endpoint_rejects_blank_query() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/v1/search",
            json={"workspace_id": str(uuid4()), "query": "   "},
        )

    assert response.status_code == 422


def test_search_endpoint_rejects_negative_minimum_score() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/v1/search",
            json={
                "workspace_id": str(uuid4()),
                "query": "evidence",
                "min_score": -0.1,
            },
        )

    assert response.status_code == 422


def test_answer_endpoint_returns_citations_and_observability_summary(
    monkeypatch,
) -> None:
    import neuralnotes.api as api

    passage = SimpleNamespace(
        chunk_id="a" * 64,
        document_id="paper-1",
        text="Dense retrieval uses learned representations.",
        page_number=1,
        start_char=0,
        end_char=46,
    )
    hit = SimpleNamespace(chunk=passage, score=1.0)

    class FakeIndex:
        def search(self, _query, *, top_k):
            assert top_k == 5
            return (hit,)

    class FakeGenerator:
        def __init__(self, **kwargs):
            assert kwargs["model_name"] == api.settings.ollama_model

        def generate(self, _question, _passages):
            return DraftAnswer(
                abstained=False,
                claims=(
                    AnswerClaim(
                        text="Dense retrieval uses learned representations.",
                        citations=(passage.chunk_id,),
                    ),
                ),
            )

    monkeypatch.setattr(api, "build_workspace_bm25_index", lambda *_a: FakeIndex())
    monkeypatch.setattr(api, "OllamaAnswerGenerator", FakeGenerator)
    monkeypatch.setattr(api, "generation_summary", lambda: {"sample_count": 1})
    with TestClient(app) as client:
        response = client.post(
            "/v1/answer",
            json={"workspace_id": str(uuid4()), "query": "How does it work?"},
        )
        summary = client.get("/v1/observability/summary")

    assert response.status_code == 200
    assert response.headers["X-Prompt-Version"]
    assert response.headers["X-Request-ID"]
    assert response.headers["X-Trace-ID"]
    assert response.json()["claims"][0]["citations"][0]["chunk_id"] == passage.chunk_id
    assert summary.json() == {"sample_count": 1}


def test_answer_endpoint_maps_ollama_failure_to_service_unavailable(
    monkeypatch,
) -> None:
    import neuralnotes.api as api

    passage = SimpleNamespace(
        chunk_id="c" * 64,
        document_id="paper-1",
        text="Evidence passage.",
        page_number=1,
        start_char=0,
        end_char=17,
    )

    class EmptyIndex:
        def search(self, *_args, **_kwargs):
            return (SimpleNamespace(chunk=passage, score=1.0),)

    class FailedGenerator:
        def __init__(self, **_kwargs):
            pass

        def generate(self, *_args, **_kwargs):
            raise OllamaGenerationError("Ollama offline")

    monkeypatch.setattr(api, "build_workspace_bm25_index", lambda *_a: EmptyIndex())
    monkeypatch.setattr(api, "OllamaAnswerGenerator", FailedGenerator)
    with TestClient(app) as client:
        response = client.post(
            "/v1/answer",
            json={"workspace_id": str(uuid4()), "query": "Anything?"},
        )

    assert response.status_code == 503
    assert response.json() == {"detail": "Ollama offline"}


def test_answer_endpoint_returns_too_many_requests_when_budget_is_exceeded(
    monkeypatch,
) -> None:
    import neuralnotes.api as api

    passage = SimpleNamespace(
        chunk_id="d" * 64,
        document_id="paper-1",
        text="Evidence passage.",
        page_number=1,
        start_char=0,
        end_char=17,
    )

    class OneHitIndex:
        def search(self, *_args, **_kwargs):
            return (SimpleNamespace(chunk=passage, score=1.0),)

    class OverBudgetGenerator:
        def __init__(self, **_kwargs):
            pass

        def generate(self, *_args, **_kwargs):
            raise GenerationBudgetExceeded("Daily output-token budget exceeded.")

    monkeypatch.setattr(api, "build_workspace_bm25_index", lambda *_a: OneHitIndex())
    monkeypatch.setattr(api, "OllamaAnswerGenerator", OverBudgetGenerator)
    with TestClient(app) as client:
        response = client.post(
            "/v1/answer",
            json={"workspace_id": str(uuid4()), "query": "Anything?"},
        )

    assert response.status_code == 429
    assert response.json() == {"detail": "Daily output-token budget exceeded."}


def test_research_endpoint_streams_safe_progress_and_cited_result(monkeypatch):
    import neuralnotes.api as api

    secret_passage = "Private source passage must appear only in final citations."
    passage = RetrievedPassage(
        chunk_id="e" * 64,
        document_id="paper-1",
        text=secret_passage,
        page_number=2,
        start_char=0,
        end_char=len(secret_passage),
    )
    answer = GroundedAnswer(
        answer="The cited finding.",
        abstained=False,
        claims=(
            CitedClaim(
                text="The cited finding.",
                citations=(passage,),
            ),
        ),
    )

    class FakeCallbacks:
        def __init__(self, **kwargs):
            assert kwargs["model_name"] == api.settings.ollama_model

        def plan_questions(self, *_args):
            return ()

        def grade_evidence(self, *_args):
            return None

        def refine_questions(self, *_args):
            return ()

        def synthesize_report(self, *_args):
            return None

    class FakeGraph:
        def stream(self, state, *, config, stream_mode, version):
            assert state["question"] == "How does it work?"
            assert config["recursion_limit"] == 30
            assert config["configurable"]["thread_id"]
            assert stream_mode == "updates"
            assert version == "v2"
            yield {"type": "updates", "data": {"plan": {"subquestions": ("Q?",)}}}
            yield {
                "type": "updates",
                "data": {
                    "retrieve": {
                        "evidence": (SimpleNamespace(passage=passage),),
                    }
                },
            }
            yield {
                "type": "updates",
                "data": {
                    "grade": {
                        "assessment": SimpleNamespace(sufficient=True),
                        "stop_reason": "evidence_sufficient",
                    }
                },
            }
            yield {
                "type": "updates",
                "data": {"synthesize": {"answer": answer}},
            }

    monkeypatch.setattr(api, "OllamaResearchCallbacks", FakeCallbacks)
    monkeypatch.setattr(api.ResearchCheckpointManager, "get", lambda _self: object())
    monkeypatch.setattr(
        api, "build_research_graph", lambda *_args, **_kwargs: FakeGraph()
    )
    with TestClient(app) as client:
        response = client.post(
            "/v1/research",
            json={"workspace_id": str(uuid4()), "query": "How does it work?"},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["X-Research-Prompt-Version"]
    assert response.headers["X-Research-Thread-ID"]
    retrieve_event = next(
        event
        for event in response.text.split("\n\n")
        if event.startswith('event: step\ndata: {"step": "retrieve"')
    )
    assert '"status": "completed"' in retrieve_event
    assert '"evidence_count": 1' in retrieve_event
    assert '"new_evidence_count": 1' in retrieve_event
    assert '"retrieval_round": 1' in retrieve_event
    before_result = response.text.split("event: result", maxsplit=1)[0]
    assert secret_passage not in before_result
    assert secret_passage in response.text
    assert 'event: done\ndata: {"status": "completed"}' in response.text


def test_research_endpoint_streams_provider_error_as_safe_event(monkeypatch):
    import neuralnotes.api as api

    class FakeCallbacks:
        def __init__(self, **_kwargs):
            pass

        def plan_questions(self, *_args):
            return ()

        def grade_evidence(self, *_args):
            return None

        def refine_questions(self, *_args):
            return ()

        def synthesize_report(self, *_args):
            return None

    class FailedGraph:
        def stream(self, *_args, **_kwargs):
            raise OllamaGenerationError("Ollama offline")
            yield  # Make this function a generator.

    monkeypatch.setattr(api, "OllamaResearchCallbacks", FakeCallbacks)
    monkeypatch.setattr(api.ResearchCheckpointManager, "get", lambda _self: object())
    monkeypatch.setattr(api, "build_research_graph", lambda *_a, **_k: FailedGraph())
    with TestClient(app) as client:
        response = client.post(
            "/v1/research",
            json={"workspace_id": str(uuid4()), "query": "Research question?"},
        )

    assert response.status_code == 200
    assert (
        'event: error\ndata: {"detail": "Ollama offline", "status_code": 503}'
        in response.text
    )


def test_research_endpoint_rejects_blank_query():
    with TestClient(app) as client:
        response = client.post(
            "/v1/research",
            json={"workspace_id": str(uuid4()), "query": "   "},
        )

    assert response.status_code == 422


def _add_search_chunk(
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
            page_number=1,
            chunk_index=0,
            start_char=0,
            end_char=len(text),
            token_count=len(text.split()),
            strategy="fixed_size",
            section_path=[],
            embedding_model="test-model",
            embedding=[0.0] * 384,
        )
    )
