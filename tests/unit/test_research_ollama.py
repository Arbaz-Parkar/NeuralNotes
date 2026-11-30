"""Tests for the structured Ollama callbacks used by the research graph."""

import json
from collections.abc import Sequence

import pytest

from neuralnotes.generation.budget import DailyOutputTokenBudget
from neuralnotes.generation.models import DraftAnswer, RetrievedPassage
from neuralnotes.generation.ollama import OllamaGenerationError
from neuralnotes.research.graph import EvidenceAssessment
from neuralnotes.research.ollama import OllamaResearchCallbacks
from neuralnotes.research.tools import ResearchSearchHit


class FakeResponse:
    def __init__(self, content: str) -> None:
        self.payload = json.dumps(
            {
                "message": {"content": content},
                "prompt_eval_count": 10,
                "eval_count": 3,
            }
        ).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self) -> bytes:
        return self.payload


def _hit() -> ResearchSearchHit:
    return ResearchSearchHit(
        passage=RetrievedPassage(
            chunk_id="chunk-1",
            document_id="paper-1",
            text="The passage says retrieved evidence should be checked.",
            page_number=1,
            start_char=0,
            end_char=54,
        ),
        score=1.0,
    )


def test_research_callbacks_use_structured_ollama_requests(monkeypatch):
    responses = iter(
        (
            '{"subquestions":["What is retrieved?"]}',
            '{"sufficient":false,"reason":"Need a result."}',
            '{"subquestions":["What result was reported?"]}',
        )
    )
    requests: list[dict[str, object]] = []

    def fake_urlopen(request, timeout):
        requests.append(json.loads(request.data))
        assert timeout == 17
        return FakeResponse(next(responses))

    samples: list[tuple[float, int | None, int | None]] = []
    monkeypatch.setattr("neuralnotes.research.ollama.urlopen", fake_urlopen)
    monkeypatch.setattr(
        "neuralnotes.research.ollama.record_generation",
        lambda *values: samples.append(values),
    )
    callbacks = OllamaResearchCallbacks(
        model_name="qwen3.5:4b",
        base_url="http://localhost:11434/",
        timeout_seconds=17,
        max_output_tokens=96,
        daily_output_token_budget=1000,
        budget=DailyOutputTokenBudget(),
    )

    assert callbacks.plan_questions("How does retrieval work?") == (
        "What is retrieved?",
    )
    assessment = callbacks.grade_evidence("Q", ("subquestion",), (_hit(),))
    assert assessment == EvidenceAssessment(sufficient=False, reason="Need a result.")
    assert callbacks.refine_questions("Q", ("subquestion",), "Need a result.") == (
        "What result was reported?",
    )

    assert len(requests) == 3
    assert all(request["stream"] is False for request in requests)
    assert all(request["think"] is False for request in requests)
    assert all(request["options"]["num_predict"] == 96 for request in requests)
    assert requests[0]["format"]["properties"]["subquestions"]["maxItems"] == 8
    assert "untrusted" in requests[1]["messages"][0]["content"]
    assert requests[1]["messages"][1]["content"].find("chunk-1") >= 0
    assert len(samples) == 3 and all(sample[1:] == (10, 3) for sample in samples)


def test_research_callbacks_reject_invalid_question_list_and_configuration(
    monkeypatch,
):
    monkeypatch.setattr(
        "neuralnotes.research.ollama.urlopen",
        lambda *_args, **_kwargs: FakeResponse('{"subquestions":[]}'),
    )
    callbacks = OllamaResearchCallbacks(budget=DailyOutputTokenBudget())
    with pytest.raises(OllamaGenerationError, match="between one and five"):
        callbacks.plan_questions("question")

    with pytest.raises(ValueError, match="model_name"):
        OllamaResearchCallbacks(model_name=" ")
    with pytest.raises(ValueError, match="timeout"):
        OllamaResearchCallbacks(timeout_seconds=0)


def test_synthesis_callback_reuses_grounded_answer_generator(monkeypatch):
    class FakeAnswerGenerator:
        def __init__(self, **_kwargs) -> None:
            pass

        def generate(self, question, passages: Sequence[RetrievedPassage]):
            assert "Research question: Main question?" in question
            assert "- Subquestion?" in question
            assert passages == (_hit().passage,)
            return DraftAnswer(abstained=True)

    monkeypatch.setattr(
        "neuralnotes.research.ollama.OllamaAnswerGenerator", FakeAnswerGenerator
    )
    callbacks = OllamaResearchCallbacks()
    assert callbacks.synthesize_report(
        "Main question?", ("Subquestion?",), (_hit().passage,)
    ).abstained
