"""Tests for collecting, summarizing, and calibrating grounding audits."""

import json
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest

from neuralnotes.evaluation import grounding, grounding_collect, grounding_judge
from neuralnotes.generation.models import (
    CitedClaim,
    GroundedAnswer,
    RetrievedPassage,
)


def _record(**overrides):
    row = {
        "query_id": "q1",
        "question": "What does the paper say?",
        "claim": "The paper says something.",
        "citations": [
            {
                "chunk_id": "chunk-1",
                "document_id": "paper-1",
                "page_number": 1,
                "text": "The paper says something.",
            }
        ],
        "label": "supported",
        "reviewer": "Arbaz",
        "note": "",
    }
    row.update(overrides)
    return row


def test_grounding_load_summary_and_markdown_include_rates_and_agreement(
    tmp_path: Path,
) -> None:
    path = tmp_path / "audit.jsonl"
    rows = [
        _record(),
        _record(reviewer="Reviewer 2", label="partially_supported"),
        _record(query_id="q2", claim="Another claim", label="unverifiable"),
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")

    records = grounding.load_audit_records(path)
    summary = grounding.summarize_audit(records, source=path.name)
    markdown = grounding._render_markdown(summary)

    assert summary["query_count"] == 2
    assert summary["reviewer_count"] == 2
    assert summary["claim_support_rate"] == 0.5
    assert summary["reviewer_agreement"][0]["paired_claim_count"] == 1
    assert "Cohen's kappa" in markdown


def test_grounding_rejects_bad_empty_and_duplicate_audits(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text("{bad json}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 1"):
        grounding.load_audit_records(path)
    path.write_text("\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no records"):
        grounding.load_audit_records(path)
    with pytest.raises(ValueError, match="At least one"):
        grounding.summarize_audit((), source="empty")

    duplicated = (
        grounding.GroundingAuditRecord.model_validate(_record()),
        grounding.GroundingAuditRecord.model_validate(_record()),
    )
    with pytest.raises(ValueError, match="only once"):
        grounding.summarize_audit(duplicated, source="duplicate")


def test_grounding_main_writes_json_and_markdown(tmp_path: Path, capsys) -> None:
    source = tmp_path / "review.jsonl"
    source.write_text(json.dumps(_record()), encoding="utf-8")
    output = tmp_path / "reports"

    assert grounding.main(["--input", str(source), "--output-dir", str(output)]) == 0
    assert len(list(output.glob("*.json"))) == 1
    assert len(list(output.glob("*.md"))) == 1
    assert "Wrote grounding JSON" in capsys.readouterr().out


def _passage(chunk_id: str = "chunk-1") -> RetrievedPassage:
    return RetrievedPassage(
        chunk_id=chunk_id,
        document_id="paper-1",
        text="A cited source.",
        page_number=1,
        start_char=0,
        end_char=15,
    )


def test_collect_review_template_flattens_claims_and_counts_abstentions(
    tmp_path: Path, monkeypatch
) -> None:
    cases = (
        SimpleNamespace(query_id="q1", question="Q1", verified=True, answerable=True),
        SimpleNamespace(query_id="q2", question="Q2", verified=True, answerable=True),
    )
    monkeypatch.setattr(grounding_collect, "load_cases", lambda *_a, **_k: cases)
    answer = GroundedAnswer(
        answer="An answer.",
        abstained=False,
        claims=(CitedClaim(text="A claim.", citations=(_passage(),)),),
    )
    monkeypatch.setattr(
        grounding_collect,
        "_request_answer",
        lambda *_a, **_k: (
            answer if _a[2] == "Q1" else GroundedAnswer(answer="", abstained=True)
        ),
    )
    output = tmp_path / "review.jsonl"

    rows, counts, failures = grounding_collect.collect_review_template(
        tmp_path / "dataset.jsonl",
        split="dev",
        workspace_id=UUID(int=1),
        endpoint="http://local/answer",
        top_k=3,
        timeout=1,
        output_path=output,
    )

    assert len(rows) == counts["claims"] == 1
    assert counts["queries"] == 2
    assert counts["abstentions"] == 1
    assert failures == []
    assert json.loads(output.read_text(encoding="utf-8"))["reviewer"] == ""


def test_collect_request_and_cli_errors_and_summary(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    from urllib.error import URLError

    monkeypatch.setattr(
        grounding_collect,
        "urlopen",
        lambda *_a, **_k: (_ for _ in ()).throw(URLError("offline")),
    )
    with pytest.raises(ValueError, match="Could not reach"):
        grounding_collect._request_answer("http://local", UUID(int=1), "Q", 2, 1)
    monkeypatch.setattr(grounding_collect, "load_cases", lambda *_a, **_k: ())
    with pytest.raises(ValueError, match="No verified"):
        grounding_collect.collect_review_template(
            tmp_path / "data",
            split="dev",
            workspace_id=UUID(int=1),
            endpoint="x",
            top_k=1,
            timeout=1,
            output_path=tmp_path / "x.jsonl",
        )

    monkeypatch.setattr(grounding_collect, "load_cases", lambda *_a, **_k: ())
    with pytest.raises(SystemExit):
        grounding_collect.main(
            [
                "--dataset",
                "missing.jsonl",
                "--workspace-id",
                str(UUID(int=1)),
                "--output",
                str(tmp_path / ".jsonl"),
            ]
        )

    # The CLI's file and summary paths are exercised with one valid mocked case.
    case = SimpleNamespace(query_id="q1", question="Q1", verified=True, answerable=True)
    monkeypatch.setattr(grounding_collect, "load_cases", lambda *_a, **_k: (case,))
    monkeypatch.setattr(
        grounding_collect,
        "_request_answer",
        lambda *_a, **_k: GroundedAnswer(answer="", abstained=True),
    )
    output = tmp_path / "cli-review.jsonl"
    assert (
        grounding_collect.main(
            [
                "--dataset",
                "dataset.jsonl",
                "--workspace-id",
                str(UUID(int=1)),
                "--output",
                str(output),
            ]
        )
        == 0
    )
    summary = json.loads(
        output.with_suffix(".summary.json").read_text(encoding="utf-8")
    )
    assert summary["abstentions"] == 1
    assert "Wrote collection summary" in capsys.readouterr().out


def test_judge_record_parses_structured_response_and_reports_errors(
    monkeypatch,
) -> None:
    record = grounding.GroundingAuditRecord.model_validate(_record())

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            content = json.dumps(
                {"label": "supported", "rationale": "Direct evidence."}
            )
            return json.dumps({"message": {"content": content}}).encode()

    seen = {}

    def fake_urlopen(request, timeout):
        seen["request"] = json.loads(request.data)
        seen["url"] = request.full_url
        return Response()

    monkeypatch.setattr(grounding_judge, "urlopen", fake_urlopen)
    verdict = grounding_judge._judge_record(
        record, model="local", base_url="http://host/", timeout=3
    )
    assert verdict.label == "supported"
    assert seen["url"] == "http://host/api/chat"
    assert seen["request"]["think"] is False

    monkeypatch.setattr(grounding_judge, "urlopen", lambda *_a, **_k: Response())

    class BadResponse(Response):
        def read(self):
            return b"not-json"

    monkeypatch.setattr(grounding_judge, "urlopen", lambda *_a, **_k: BadResponse())
    with pytest.raises(ValueError, match="invalid grounding-judge"):
        grounding_judge._judge_record(
            record, model="local", base_url="http://host", timeout=3
        )


def test_judge_cli_writes_confusion_matrix_and_kappa(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    source = tmp_path / "labeled.jsonl"
    source.write_text(json.dumps(_record()), encoding="utf-8")
    monkeypatch.setattr(
        grounding_judge,
        "_judge_record",
        lambda *_a, **_k: grounding_judge._JudgeVerdict(
            label="supported", rationale="The citation supports it."
        ),
    )
    output = tmp_path / "reports"
    assert (
        grounding_judge.main(
            ["--input", str(source), "--output-dir", str(output), "--model", "local"]
        )
        == 0
    )
    report = json.loads(next(output.glob("*.json")).read_text(encoding="utf-8"))
    assert report["exact_agreement"] == 1
    assert report["confusion_matrix"]["supported"]["supported"] == 1
    assert grounding_judge._cohens_kappa([], []) is None
    assert "Wrote judge calibration Markdown" in capsys.readouterr().out
