"""Tests for the resumable human claim-review prompt."""

import json
from pathlib import Path

import pytest

from neuralnotes.evaluation.grounding_review import (
    _load_collected_claims,
    main,
    review_claims,
)


def _collected(query_id: str, claim: str) -> dict[str, object]:
    return {
        "query_id": query_id,
        "question": "What did the paper find?",
        "claim": claim,
        "citations": [
            {
                "chunk_id": "chunk-1",
                "document_id": "paper-1",
                "page_number": 1,
                "text": "The cited source passage.",
            }
        ],
        "label": "",
        "reviewer": "",
        "note": "",
    }


def test_review_saves_each_label_and_can_resume(tmp_path: Path) -> None:
    source = tmp_path / "claims.jsonl"
    source.write_text(
        "\n".join(
            json.dumps(row)
            for row in (
                _collected("q1", "Claim one."),
                _collected("q2", "Claim two."),
            )
        ),
        encoding="utf-8",
    )
    claims = _load_collected_claims(source)
    output = tmp_path / "human-review.jsonl"
    answers = iter(("s", "q"))
    shown: list[str] = []

    reviewed, stopped = review_claims(
        claims,
        output_path=output,
        reviewer="Arbaz",
        read_input=lambda _prompt: next(answers),
        write_output=shown.append,
    )

    assert (reviewed, stopped) == (1, True)
    assert "Cited passage(s):" in shown
    first = json.loads(output.read_text(encoding="utf-8"))
    assert first["label"] == "supported"
    assert first["reviewer"] == "Arbaz"

    answers = iter(("x", "p", "The passage omits a qualification."))
    reviewed, stopped = review_claims(
        claims,
        output_path=output,
        reviewer="Arbaz",
        read_input=lambda _prompt: next(answers),
        write_output=shown.append,
    )
    assert (reviewed, stopped) == (1, False)
    assert "Choose s, p, u, v, or q." in shown
    rows = [
        json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()
    ]
    assert [row["label"] for row in rows] == ["supported", "partially_supported"]
    assert rows[1]["note"] == "The passage omits a qualification."


def test_review_requires_notes_for_non_supported_labels(tmp_path: Path) -> None:
    claims = (
        _load_collected_claims(
            _write_claim_file(tmp_path / "claims.jsonl", _collected("q1", "Claim."))
        )[0],
    )
    answers = iter(("u", "", "Contradicted by the cited text."))
    shown: list[str] = []

    reviewed, stopped = review_claims(
        claims,
        output_path=tmp_path / "review.jsonl",
        reviewer="Arbaz",
        read_input=lambda _prompt: next(answers),
        write_output=shown.append,
    )

    assert (reviewed, stopped) == (1, False)
    assert "Please enter a short reason for this judgment." in shown


def test_review_cli_rejects_same_input_and_output_and_invalid_jsonl(
    tmp_path: Path,
) -> None:
    with pytest.raises(SystemExit):
        main(
            [
                "--input",
                str(tmp_path / "same.jsonl"),
                "--output",
                str(tmp_path / "same.jsonl"),
                "--reviewer",
                "Arbaz",
            ]
        )

    broken = tmp_path / "broken.jsonl"
    broken.write_text("not-json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 1"):
        _load_collected_claims(broken)


def _write_claim_file(path: Path, row: dict[str, object]) -> Path:
    path.write_text(json.dumps(row), encoding="utf-8")
    return path
