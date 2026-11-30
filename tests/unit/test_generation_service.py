"""Tests for grounded answer validation and the local Ollama adapter."""

import json
from collections.abc import Sequence

import pytest

from neuralnotes.generation.models import (
    AnswerClaim,
    DraftAnswer,
    RetrievedPassage,
)
from neuralnotes.generation.ollama import OllamaAnswerGenerator, OllamaGenerationError
from neuralnotes.generation.service import generate_grounded_answer


def _passage(chunk_id: str = "chunk-1") -> RetrievedPassage:
    return RetrievedPassage(
        chunk_id=chunk_id,
        document_id="paper-1",
        text="Dense representations use a dual encoder.",
        page_number=1,
        start_char=0,
        end_char=43,
    )


class FakeGenerator:
    def __init__(self, draft: DraftAnswer) -> None:
        self.draft = draft
        self.calls: list[tuple[str, tuple[RetrievedPassage, ...]]] = []

    def generate(
        self, question: str, passages: Sequence[RetrievedPassage]
    ) -> DraftAnswer:
        self.calls.append((question, tuple(passages)))
        return self.draft


def test_grounded_service_resolves_citations_and_normalizes_question() -> None:
    passage = _passage()
    generator = FakeGenerator(
        DraftAnswer(
            abstained=False,
            claims=(
                AnswerClaim(
                    text="Dense representations use a dual encoder.",
                    citations=("chunk-1",),
                ),
            ),
        )
    )

    answer = generate_grounded_answer("  How are they learned?  ", [passage], generator)

    assert answer.answer == "Dense representations use a dual encoder."
    assert answer.claims[0].citations == (passage,)
    assert generator.calls == [("How are they learned?", (passage,))]


def test_grounded_service_abstains_without_passages_or_from_generator() -> None:
    passage = _passage()
    generator = FakeGenerator(DraftAnswer(abstained=True))

    assert generate_grounded_answer("question", [], generator).abstained
    assert generator.calls == []
    assert generate_grounded_answer("question", [passage], generator).abstained


@pytest.mark.parametrize("question", ["", "  "])
def test_grounded_service_rejects_blank_question(question: str) -> None:
    with pytest.raises(ValueError, match="question"):
        generate_grounded_answer(
            question, [_passage()], FakeGenerator(DraftAnswer(abstained=True))
        )


def test_grounded_service_rejects_duplicate_passage_ids_and_unknown_citations() -> None:
    passage = _passage()
    with pytest.raises(ValueError, match="unique"):
        generate_grounded_answer(
            "q", [passage, passage], FakeGenerator(DraftAnswer(abstained=True))
        )
    generator = FakeGenerator(
        DraftAnswer(
            abstained=False,
            claims=(AnswerClaim(text="claim", citations=("missing",)),),
        )
    )
    with pytest.raises(ValueError, match="unknown chunk ids"):
        generate_grounded_answer("q", [passage], generator)


class FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self) -> bytes:
        return self.payload


def test_ollama_generator_sends_schema_and_records_token_metadata(monkeypatch) -> None:
    content = DraftAnswer(
        abstained=False,
        claims=(AnswerClaim(text="Grounded answer.", citations=("chunk-1",)),),
    ).model_dump_json()
    seen: dict[str, object] = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["timeout"] = timeout
        seen["body"] = json.loads(request.data)
        return FakeResponse(
            {
                "message": {"content": content},
                "prompt_eval_count": 11,
                "eval_count": 7,
                "total_duration": 2_000_000,
            }
        )

    samples: list[tuple[float, int | None, int | None]] = []
    monkeypatch.setattr("neuralnotes.generation.ollama.urlopen", fake_urlopen)
    monkeypatch.setattr(
        "neuralnotes.generation.ollama.record_generation", lambda *v: samples.append(v)
    )
    result = OllamaAnswerGenerator(
        base_url="http://localhost:11434", max_output_tokens=99
    ).generate("Q", [_passage()])

    assert result.claims[0].citations == ("chunk-1",)
    assert seen["url"] == "http://localhost:11434/api/chat"
    body = seen["body"]
    assert body["think"] is False
    assert body["options"]["num_predict"] == 99
    assert body["format"]["type"] == "object"
    assert samples[0][1:] == (11, 7)


def test_ollama_generator_rejects_invalid_configuration_and_response(
    monkeypatch,
) -> None:
    with pytest.raises(ValueError, match="model_name"):
        OllamaAnswerGenerator(model_name=" ")
    with pytest.raises(ValueError, match="base_url"):
        OllamaAnswerGenerator(base_url=" ")
    with pytest.raises(ValueError, match="timeout"):
        OllamaAnswerGenerator(timeout_seconds=0)
    with pytest.raises(ValueError, match="max_output_tokens"):
        OllamaAnswerGenerator(max_output_tokens=0)
    with pytest.raises(ValueError, match="daily_output_token_budget"):
        OllamaAnswerGenerator(daily_output_token_budget=-1)

    monkeypatch.setattr(
        "neuralnotes.generation.ollama.urlopen",
        lambda *_args, **_kwargs: FakeResponse({"message": {"content": "bad"}}),
    )
    with pytest.raises(OllamaGenerationError, match="schema"):
        OllamaAnswerGenerator().generate("Q", [_passage()])


def test_ollama_generator_translates_connection_and_json_errors(monkeypatch) -> None:
    from urllib.error import URLError

    monkeypatch.setattr(
        "neuralnotes.generation.ollama.urlopen",
        lambda *_a, **_k: (_ for _ in ()).throw(URLError("offline")),
    )
    with pytest.raises(OllamaGenerationError, match="Could not reach"):
        OllamaAnswerGenerator().generate("Q", [_passage()])
    monkeypatch.setattr(
        "neuralnotes.generation.ollama.urlopen",
        lambda *_a, **_k: FakeResponse({"bad": "json"}),
    )
    with pytest.raises(OllamaGenerationError, match="schema"):
        OllamaAnswerGenerator().generate("Q", [_passage()])
