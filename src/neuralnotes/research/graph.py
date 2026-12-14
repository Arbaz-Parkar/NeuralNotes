"""Bounded LangGraph workflow for multi-step, cited workspace research."""

import os
from collections.abc import Callable, Sequence
from typing import TypedDict
from uuid import UUID

# LangGraph reads this setting when its checkpoint serializer is imported.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from neuralnotes.generation.models import DraftAnswer, GroundedAnswer, RetrievedPassage
from neuralnotes.generation.service import generate_grounded_answer
from neuralnotes.research.tools import ResearchSearchHit, search_notes

MAX_INITIAL_SUBQUESTIONS = 5
MAX_TOTAL_SUBQUESTIONS = 8
DEFAULT_MAX_REFINEMENTS = 2


class EvidenceAssessment(BaseModel):
    """Structured sufficiency judgment returned by a workflow grader."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    sufficient: bool
    reason: str = Field(min_length=1, max_length=1_000)


class ResearchState(TypedDict, total=False):
    """Typed shared state passed between research graph nodes."""

    workspace_id: UUID
    question: str
    subquestions: tuple[str, ...]
    evidence: tuple[ResearchSearchHit, ...]
    searched_subquestions: tuple[str, ...]
    retrieval_round: int
    retrieval_trace: tuple[dict[str, object], ...]
    new_evidence_count: int
    refinement_count: int
    assessment: EvidenceAssessment
    stop_reason: str
    answer: GroundedAnswer


PlanQuestions = Callable[[str], Sequence[str]]
GradeEvidence = Callable[
    [str, Sequence[str], Sequence[ResearchSearchHit]], EvidenceAssessment
]
RefineQuestions = Callable[[str, Sequence[str], str], Sequence[str]]
SynthesizeReport = Callable[
    [str, Sequence[str], Sequence[RetrievedPassage]], DraftAnswer
]


def build_research_graph(
    session: Session,
    *,
    plan_questions: PlanQuestions,
    grade_evidence: GradeEvidence,
    refine_questions: RefineQuestions,
    synthesize_report: SynthesizeReport,
    top_k: int = 5,
    max_refinements: int = DEFAULT_MAX_REFINEMENTS,
    checkpointer: BaseCheckpointSaver | None = None,
):
    """Compile a bounded research graph around injected model operations.

    Model callbacks remain provider-neutral. Retrieval uses the shared,
    workspace-scoped ``search_notes`` tool, and final citations are resolved
    against the passages collected during this graph run.
    """
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 10:
        raise ValueError("top_k must be between 1 and 10 for research runs.")
    if (
        isinstance(max_refinements, bool)
        or not isinstance(max_refinements, int)
        or not 0 <= max_refinements <= 5
    ):
        raise ValueError("max_refinements must be an integer between 0 and 5.")

    def plan(state: ResearchState) -> dict[str, object]:
        questions = _normalize_questions(
            plan_questions(state["question"]), maximum=MAX_INITIAL_SUBQUESTIONS
        )
        return {
            "subquestions": questions,
            "evidence": (),
            "searched_subquestions": (),
            "retrieval_round": 0,
            "retrieval_trace": (),
            "new_evidence_count": 0,
            "refinement_count": 0,
        }

    def retrieve(state: ResearchState) -> dict[str, object]:
        evidence_by_id = {
            hit.passage.chunk_id: hit for hit in state.get("evidence", ())
        }
        searched_subquestions = state.get("searched_subquestions", ())
        searched_set = set(searched_subquestions)
        pending_subquestions = tuple(
            question
            for question in state["subquestions"]
            if question not in searched_set
        )
        retrieval_trace: list[dict[str, object]] = []
        new_evidence_count = 0
        for subquestion in pending_subquestions:
            hits = search_notes(
                session,
                state["workspace_id"],
                subquestion,
                top_k=top_k,
            )
            retrieval_trace.append(
                {
                    "subquestion": subquestion,
                    "hit_count": len(hits),
                    "hits": tuple(
                        {
                            "chunk_id": hit.passage.chunk_id,
                            "document_id": hit.passage.document_id,
                            "score": hit.score,
                        }
                        for hit in hits
                    ),
                }
            )
            for hit in hits:
                if hit.passage.chunk_id not in evidence_by_id:
                    evidence_by_id[hit.passage.chunk_id] = hit
                    new_evidence_count += 1
        return {
            "evidence": tuple(evidence_by_id.values()),
            "searched_subquestions": (searched_subquestions + pending_subquestions),
            "retrieval_round": state.get("retrieval_round", 0) + 1,
            "retrieval_trace": tuple(retrieval_trace),
            "new_evidence_count": new_evidence_count,
        }

    def grade(state: ResearchState) -> dict[str, object]:
        assessment = grade_evidence(
            state["question"], state["subquestions"], state.get("evidence", ())
        )
        if assessment.sufficient:
            stop_reason = "evidence_sufficient"
        elif (
            state.get("retrieval_round", 0) > 1
            and state.get("new_evidence_count", 0) == 0
        ):
            stop_reason = "no_new_evidence"
        elif state.get("refinement_count", 0) >= max_refinements:
            stop_reason = "refinement_limit_reached"
        else:
            stop_reason = "evidence_needs_refinement"
        return {"assessment": assessment, "stop_reason": stop_reason}

    def route_after_grade(state: ResearchState) -> str:
        return (
            "refine"
            if state["stop_reason"] == "evidence_needs_refinement"
            else "synthesize"
        )

    def refine(state: ResearchState) -> dict[str, object]:
        additions = _normalize_questions(
            refine_questions(
                state["question"],
                state["subquestions"],
                state["assessment"].reason,
            ),
            maximum=MAX_TOTAL_SUBQUESTIONS,
            allow_empty=True,
        )
        existing = set(state["subquestions"])
        new_questions = tuple(
            question for question in additions if question not in existing
        )
        combined = state["subquestions"] + new_questions
        if not new_questions:
            return {
                "stop_reason": "refinement_stalled",
                "refinement_count": state.get("refinement_count", 0) + 1,
            }
        if len(combined) > MAX_TOTAL_SUBQUESTIONS:
            combined = combined[:MAX_TOTAL_SUBQUESTIONS]
        return {
            "subquestions": combined,
            "refinement_count": state.get("refinement_count", 0) + 1,
        }

    def route_after_refine(state: ResearchState) -> str:
        return (
            "synthesize" if state["stop_reason"] == "refinement_stalled" else "retrieve"
        )

    def synthesize(state: ResearchState) -> dict[str, object]:
        passages = tuple(hit.passage for hit in state.get("evidence", ()))
        draft = synthesize_report(state["question"], state["subquestions"], passages)
        answer = generate_grounded_answer(
            state["question"], passages, _FixedDraft(draft)
        )
        return {"answer": answer}

    builder = StateGraph(ResearchState)
    builder.add_node("plan", plan)
    builder.add_node("retrieve", retrieve)
    builder.add_node("grade", grade)
    builder.add_node("refine", refine)
    builder.add_node("synthesize", synthesize)
    builder.add_edge(START, "plan")
    builder.add_edge("plan", "retrieve")
    builder.add_edge("retrieve", "grade")
    builder.add_conditional_edges("grade", route_after_grade)
    builder.add_conditional_edges("refine", route_after_refine)
    builder.add_edge("synthesize", END)
    return builder.compile(checkpointer=checkpointer)


def _normalize_questions(
    questions: Sequence[str], *, maximum: int, allow_empty: bool = False
) -> tuple[str, ...]:
    normalized = tuple(
        dict.fromkeys(
            question.strip()
            for question in questions
            if isinstance(question, str) and question.strip()
        )
    )
    if not normalized and not allow_empty:
        raise ValueError("Research planning must return at least one subquestion.")
    if len(normalized) > maximum:
        raise ValueError(
            f"Research planning may return at most {maximum} subquestions."
        )
    return normalized


class _FixedDraft:
    """Adapt an already-created draft to the answer service protocol."""

    def __init__(self, draft: DraftAnswer) -> None:
        self._draft = draft

    def generate(
        self, question: str, passages: Sequence[RetrievedPassage]
    ) -> DraftAnswer:
        del question, passages
        return self._draft
