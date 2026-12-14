"""HTTP API application, health check, and workspace-scoped search."""

import json
import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session, sessionmaker

from neuralnotes.database import (
    create_database_engine,
    create_database_session_factory,
)
from neuralnotes.db.retrieval import build_workspace_bm25_index
from neuralnotes.generation import (
    GroundedAnswer,
    OllamaAnswerGenerator,
    OllamaGenerationError,
    RetrievedPassage,
    generate_grounded_answer,
)
from neuralnotes.generation.budget import GenerationBudgetExceeded
from neuralnotes.generation.prompts import ACTIVE_ANSWER_PROMPT_VERSION
from neuralnotes.logging_config import configure_logging
from neuralnotes.research.checkpoint import ResearchCheckpointManager
from neuralnotes.research.deadline import ResearchDeadline, ResearchDeadlineExceeded
from neuralnotes.research.graph import build_research_graph
from neuralnotes.research.ollama import OllamaResearchCallbacks
from neuralnotes.research.prompts import RESEARCH_PROMPT_VERSION
from neuralnotes.settings import Settings
from neuralnotes.telemetry import generation_summary, tracer

settings = Settings()
logger = logging.getLogger(__name__)


class SearchRequest(BaseModel):
    """Input for a lexical search within one workspace."""

    workspace_id: UUID
    query: str = Field(min_length=1, max_length=2_000)
    top_k: int = Field(default=5, ge=1, le=50)
    min_score: float | None = Field(default=None, ge=0.0)

    @field_validator("query")
    @classmethod
    def require_non_whitespace_query(cls, value: str) -> str:
        """Reject queries that contain no searchable characters."""
        query = value.strip()
        if not query:
            raise ValueError("query must contain at least one non-whitespace character")
        return query


class ResearchRequest(BaseModel):
    """Input for a bounded multi-step research run in one workspace."""

    workspace_id: UUID
    query: str = Field(min_length=1, max_length=2_000)
    top_k: int = Field(default=5, ge=1, le=10)

    @field_validator("query")
    @classmethod
    def require_non_whitespace_query(cls, value: str) -> str:
        """Reject research requests without a meaningful question."""
        query = value.strip()
        if not query:
            raise ValueError("query must contain at least one non-whitespace character")
        return query


class SearchResult(BaseModel):
    """One passage returned by workspace-scoped lexical search."""

    chunk_id: str
    document_id: str
    text: str
    page_number: int
    start_char: int
    end_char: int
    score: float


class SearchResponse(BaseModel):
    """Ranked passage results for a search request."""

    results: list[SearchResult]
    abstained: bool
    min_score: float | None


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Create the shared database pool and release it at application shutdown."""
    configure_logging(settings.log_level)
    engine = create_database_engine(settings)
    application.state.session_factory = create_database_session_factory(engine)
    checkpoint_manager = ResearchCheckpointManager(settings.database_url)
    application.state.research_checkpoint_manager = checkpoint_manager
    try:
        yield
    finally:
        checkpoint_manager.close()
        engine.dispose()


app = FastAPI(title=settings.app_name, lifespan=lifespan)


@app.middleware("http")
async def log_request(request: Request, call_next):
    """Attach a request id and log request outcome without logging its body."""
    request_id = uuid4()
    started_at = perf_counter()
    with tracer.start_as_current_span("http.request") as span:
        span.set_attribute("http.request.method", request.method)
        span.set_attribute("url.path", request.url.path)
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("request failed", extra={"request_id": request_id})
            raise

        duration_ms = (perf_counter() - started_at) * 1_000
        span.set_attribute("http.response.status_code", response.status_code)
        span.set_attribute("request.duration_ms", duration_ms)
        trace_id = format(span.get_span_context().trace_id, "032x")
        response.headers["X-Request-ID"] = str(request_id)
        response.headers["X-Trace-ID"] = trace_id
        logger.info(
            "request completed method=%s path=%s status_code=%s duration_ms=%.2f",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            extra={"request_id": request_id},
        )
        return response


def get_db_session(request: Request) -> Iterator[Session]:
    """Yield a request-scoped SQLAlchemy session and close it afterward."""
    session_factory: sessionmaker[Session] = request.app.state.session_factory
    with session_factory() as session:
        yield session


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    """Report that the API process is responding."""
    return {"status": "ok"}


@app.get("/v1/observability/summary", tags=["observability"])
def observability_summary() -> dict[str, int | float | None]:
    """Return bounded, process-local generation latency and token summaries."""
    return generation_summary()


@app.post("/v1/search", response_model=SearchResponse, tags=["retrieval"])
def search_workspace(
    request: SearchRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> SearchResponse:
    """Return the highest-scoring BM25 passages from the requested workspace."""
    with tracer.start_as_current_span("retrieval") as span:
        index = build_workspace_bm25_index(session, request.workspace_id)
        hits = index.search(request.query, top_k=request.top_k)
        if request.min_score is not None:
            hits = tuple(hit for hit in hits if hit.score >= request.min_score)
        span.set_attribute("retrieval.result_count", len(hits))
    return SearchResponse(
        results=[
            SearchResult(
                chunk_id=hit.chunk.chunk_id,
                document_id=hit.chunk.document_id,
                text=hit.chunk.text,
                page_number=hit.chunk.page_number,
                start_char=hit.chunk.start_char,
                end_char=hit.chunk.end_char,
                score=hit.score,
            )
            for hit in hits
        ],
        abstained=request.min_score is not None and not hits,
        min_score=request.min_score,
    )


@app.post("/v1/answer", response_model=GroundedAnswer, tags=["generation"])
def answer_workspace(
    request: SearchRequest,
    session: Annotated[Session, Depends(get_db_session)],
    response: Response,
) -> GroundedAnswer:
    """Generate a cited answer from workspace-scoped BM25 passages."""
    with tracer.start_as_current_span("retrieval") as span:
        index = build_workspace_bm25_index(session, request.workspace_id)
        hits = index.search(request.query, top_k=request.top_k)
        if request.min_score is not None:
            hits = tuple(hit for hit in hits if hit.score >= request.min_score)
        span.set_attribute("retrieval.result_count", len(hits))

    passages = tuple(
        RetrievedPassage(
            chunk_id=hit.chunk.chunk_id,
            document_id=hit.chunk.document_id,
            text=hit.chunk.text,
            page_number=hit.chunk.page_number,
            start_char=hit.chunk.start_char,
            end_char=hit.chunk.end_char,
        )
        for hit in hits
    )
    generator = OllamaAnswerGenerator(
        model_name=settings.ollama_model,
        base_url=settings.ollama_base_url,
        timeout_seconds=settings.ollama_timeout_seconds,
        max_output_tokens=settings.ollama_max_output_tokens,
        daily_output_token_budget=settings.ollama_daily_output_token_budget,
    )
    response.headers["X-Prompt-Version"] = ACTIVE_ANSWER_PROMPT_VERSION
    try:
        with tracer.start_as_current_span("generation") as span:
            span.set_attribute("llm.model", settings.ollama_model)
            span.set_attribute("prompt.version", ACTIVE_ANSWER_PROMPT_VERSION)
            answer = generate_grounded_answer(request.query, passages, generator)
            span.set_attribute("answer.abstained", answer.abstained)
            span.set_attribute("answer.claim_count", len(answer.claims))
            return answer
    except GenerationBudgetExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except OllamaGenerationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/v1/research", tags=["research"])
def research_workspace(
    request: ResearchRequest,
    session: Annotated[Session, Depends(get_db_session)],
    http_request: Request,
) -> StreamingResponse:
    """Stream safe research-step events and a final citation-checked report."""
    deadline = ResearchDeadline(settings.research_timeout_seconds)
    checkpoint_manager: ResearchCheckpointManager = (
        http_request.app.state.research_checkpoint_manager
    )
    try:
        checkpointer = checkpoint_manager.get()
    except Exception as exc:
        logger.exception("could not initialize research checkpoint storage")
        raise HTTPException(
            status_code=503, detail="Research checkpoint storage is unavailable."
        ) from exc

    thread_id = str(uuid4())
    callbacks = OllamaResearchCallbacks(
        model_name=settings.ollama_model,
        base_url=settings.ollama_base_url,
        timeout_seconds=settings.ollama_timeout_seconds,
        max_output_tokens=settings.ollama_max_output_tokens,
        synthesis_max_output_tokens=settings.research_synthesis_max_output_tokens,
        daily_output_token_budget=settings.ollama_daily_output_token_budget,
        deadline=deadline,
    )
    graph = build_research_graph(
        session,
        plan_questions=callbacks.plan_questions,
        grade_evidence=callbacks.grade_evidence,
        refine_questions=callbacks.refine_questions,
        synthesize_report=callbacks.synthesize_report,
        top_k=request.top_k,
        checkpointer=checkpointer,
    )

    def stream_events() -> Iterator[str]:
        try:
            with tracer.start_as_current_span("research") as span:
                for part in graph.stream(
                    {
                        "workspace_id": request.workspace_id,
                        "question": request.query,
                    },
                    config={
                        "recursion_limit": 30,
                        "configurable": {"thread_id": thread_id},
                    },
                    stream_mode="updates",
                    version="v2",
                ):
                    deadline.check()
                    if part["type"] != "updates":
                        continue
                    for node_name, update in part["data"].items():
                        event_payload: dict[str, object] = {
                            "step": node_name,
                            "status": "completed",
                        }
                        if node_name == "plan":
                            event_payload["subquestion_count"] = len(
                                update.get("subquestions", ())
                            )
                        elif node_name == "retrieve":
                            event_payload["evidence_count"] = len(
                                update.get("evidence", ())
                            )
                            event_payload["new_evidence_count"] = update.get(
                                "new_evidence_count", 0
                            )
                            event_payload["retrieval_round"] = update.get(
                                "retrieval_round", 1
                            )
                            event_payload["subquestion_results"] = update.get(
                                "retrieval_trace", ()
                            )
                        elif node_name == "grade":
                            assessment = update.get("assessment")
                            if assessment is not None:
                                event_payload["sufficient"] = assessment.sufficient
                            event_payload["stop_reason"] = update.get("stop_reason")
                        elif node_name == "refine":
                            event_payload["subquestion_count"] = len(
                                update.get("subquestions", ())
                            )
                            event_payload["refinement_count"] = update.get(
                                "refinement_count", 0
                            )
                            event_payload["stop_reason"] = update.get("stop_reason")
                        elif node_name == "synthesize":
                            answer = update["answer"]
                            event_payload["claim_count"] = len(answer.claims)
                            event_payload["abstained"] = answer.abstained
                            span.set_attribute("research.abstained", answer.abstained)
                            span.set_attribute(
                                "research.claim_count", len(answer.claims)
                            )
                            yield _sse_event("step", event_payload)
                            yield _sse_event("result", answer.model_dump(mode="json"))
                            continue
                        if node_name == "grade":
                            span.set_attribute(
                                "research.evidence_sufficient",
                                bool(event_payload.get("sufficient", False)),
                            )
                        yield _sse_event("step", event_payload)
                deadline.check()
                yield _sse_event("done", {"status": "completed"})
        except GenerationBudgetExceeded as exc:
            yield _sse_event("error", {"detail": str(exc), "status_code": 429})
        except ResearchDeadlineExceeded as exc:
            yield _sse_event("error", {"detail": str(exc), "status_code": 504})
        except OllamaGenerationError as exc:
            yield _sse_event("error", {"detail": str(exc), "status_code": 503})
        except Exception:
            logger.exception("research stream failed")
            yield _sse_event(
                "error",
                {"detail": "Research workflow failed.", "status_code": 500},
            )

    return StreamingResponse(
        stream_events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Research-Prompt-Version": RESEARCH_PROMPT_VERSION,
            "X-Research-Thread-ID": thread_id,
        },
    )


def _sse_event(event: str, payload: dict[str, object]) -> str:
    """Serialize one server-sent event as a single-line JSON data block."""
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
