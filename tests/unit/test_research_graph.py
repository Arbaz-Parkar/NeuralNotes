"""Tests for the bounded LangGraph research workflow."""

from collections.abc import Sequence
from uuid import uuid4

import pytest

import neuralnotes.research.graph as research_graph
from neuralnotes.generation.models import (
    AnswerClaim,
    DraftAnswer,
    RetrievedPassage,
)
from neuralnotes.research.graph import EvidenceAssessment, build_research_graph
from neuralnotes.research.tools import ResearchSearchHit


def _hit(chunk_id: str = "chunk-1") -> ResearchSearchHit:
    return ResearchSearchHit(
        passage=RetrievedPassage(
            chunk_id=chunk_id,
            document_id="paper-1",
            text="Dense retrievers encode questions and passages.",
            page_number=1,
            start_char=0,
            end_char=47,
        ),
        score=1.0,
    )


def _build_graph(
    monkeypatch,
    *,
    grades: Sequence[EvidenceAssessment],
    refinements: Sequence[Sequence[str]] = (),
    draft: DraftAnswer | None = None,
    plan: Sequence[str] = ("How are questions encoded?",),
    max_refinements: int = 2,
):
    retrieval_calls: list[str] = []
    grade_calls = iter(grades)
    refinement_calls = iter(refinements)

    def fake_search(_session, _workspace_id, query, *, top_k):
        retrieval_calls.append(query)
        assert top_k == 5
        return (_hit(),)

    monkeypatch.setattr(research_graph, "search_notes", fake_search)
    graph = build_research_graph(
        None,
        plan_questions=lambda _question: plan,
        grade_evidence=lambda *_args: next(grade_calls),
        refine_questions=lambda *_args: next(refinement_calls),
        synthesize_report=lambda *_args: (
            draft
            or DraftAnswer(
                abstained=False,
                claims=(
                    AnswerClaim(
                        text="Dense retrieval encodes both.", citations=("chunk-1",)
                    ),
                ),
            )
        ),
        max_refinements=max_refinements,
    )
    result = graph.invoke(
        {"question": "How does dense retrieval work?", "workspace_id": uuid4()}
    )
    return result, retrieval_calls


def test_research_graph_plans_retrieves_grades_and_validates_citations(monkeypatch):
    result, retrieval_calls = _build_graph(
        monkeypatch,
        grades=(
            EvidenceAssessment(sufficient=True, reason="Evidence covers the question."),
        ),
    )

    assert retrieval_calls == ["How are questions encoded?"]
    assert result["stop_reason"] == "evidence_sufficient"
    assert result["answer"].answer == "Dense retrieval encodes both."
    assert result["answer"].claims[0].citations[0].chunk_id == "chunk-1"


def test_research_graph_refines_and_stops_at_hard_limit(monkeypatch):
    insufficient = EvidenceAssessment(sufficient=False, reason="Need passage side.")
    result, retrieval_calls = _build_graph(
        monkeypatch,
        grades=(insufficient, insufficient),
        refinements=(("How are passages encoded?",),),
        max_refinements=1,
    )

    assert retrieval_calls == [
        "How are questions encoded?",
        "How are questions encoded?",
        "How are passages encoded?",
    ]
    assert result["refinement_count"] == 1
    assert result["stop_reason"] == "refinement_limit_reached"
    assert len(result["subquestions"]) == 2


@pytest.mark.parametrize("refinement", [(), ("How are questions encoded?",)])
def test_research_graph_stops_when_refinement_adds_no_new_question(
    monkeypatch, refinement
):
    insufficient = EvidenceAssessment(sufficient=False, reason="Need more detail.")
    result, _ = _build_graph(
        monkeypatch,
        grades=(insufficient,),
        refinements=(refinement,),
    )

    assert result["stop_reason"] == "refinement_stalled"
    assert result["refinement_count"] == 1


def test_research_graph_rejects_unretrieved_citation(monkeypatch):
    invalid_draft = DraftAnswer(
        abstained=False,
        claims=(AnswerClaim(text="Unsupported citation.", citations=("missing",)),),
    )

    with pytest.raises(ValueError, match="unknown chunk ids"):
        _build_graph(
            monkeypatch,
            grades=(EvidenceAssessment(sufficient=True, reason="Enough."),),
            draft=invalid_draft,
        )


@pytest.mark.parametrize("kwargs", [{"top_k": 0}, {"max_refinements": 6}])
def test_research_graph_rejects_unsafe_run_limits(kwargs):
    with pytest.raises(ValueError):
        build_research_graph(
            None,
            plan_questions=lambda _question: ("subquestion",),
            grade_evidence=lambda *_args: EvidenceAssessment(
                sufficient=True, reason="Enough."
            ),
            refine_questions=lambda *_args: (),
            synthesize_report=lambda *_args: DraftAnswer(abstained=True),
            **kwargs,
        )
