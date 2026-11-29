"""Interactively label collected answer claims for a human grounding audit."""

import argparse
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from neuralnotes.evaluation.grounding import (
    CitationEvidence,
    GroundingAuditRecord,
)

ReviewLabel = Literal["supported", "partially_supported", "unsupported", "unverifiable"]
_LABEL_KEYS: dict[str, ReviewLabel] = {
    "s": "supported",
    "p": "partially_supported",
    "u": "unsupported",
    "v": "unverifiable",
}


class _CollectedClaim(BaseModel):
    """Unreviewed claim row produced by the grounding collector."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    query_id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    claim: str = Field(min_length=1)
    citations: tuple[CitationEvidence, ...] = Field(min_length=1)
    label: str = ""
    reviewer: str = ""
    note: str = ""


def _load_collected_claims(path: Path) -> tuple[_CollectedClaim, ...]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ValueError(f"Could not read collected claims: {path}") from exc

    claims: list[_CollectedClaim] = []
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            claims.append(_CollectedClaim.model_validate_json(line))
        except ValidationError as exc:
            raise ValueError(
                f"Invalid collected claim on line {line_number}: {exc}"
            ) from exc
    if not claims:
        raise ValueError(f"Collected-claims file contains no records: {path}")
    return tuple(claims)


def _load_completed(path: Path, reviewer: str) -> set[tuple[str, str]]:
    if not path.exists():
        return set()
    completed: set[tuple[str, str]] = set()
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        if not line.strip():
            continue
        try:
            record = GroundingAuditRecord.model_validate_json(line)
        except ValidationError as exc:
            raise ValueError(
                f"Invalid existing review on line {line_number}: {exc}"
            ) from exc
        if record.reviewer == reviewer:
            completed.add((record.query_id, record.claim.strip().casefold()))
    return completed


def _prompt_label(read_input=input, write_output=print) -> ReviewLabel | None:
    choices = (
        "s=supported, p=partially_supported, u=unsupported, v=unverifiable, q=quit"
    )
    while True:
        choice = read_input(f"Label ({choices}): ").strip().casefold()
        if choice == "q":
            return None
        if choice in _LABEL_KEYS:
            return _LABEL_KEYS[choice]
        write_output("Choose s, p, u, v, or q.")


def review_claims(
    claims: tuple[_CollectedClaim, ...],
    *,
    output_path: Path,
    reviewer: str,
    read_input=input,
    write_output=print,
) -> tuple[int, bool]:
    """Prompt for human judgments and append each completed judgment at once."""
    completed = _load_completed(output_path, reviewer)
    remaining = [
        claim
        for claim in claims
        if (claim.query_id, claim.claim.strip().casefold()) not in completed
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    reviewed = 0
    for index, claim in enumerate(remaining, start=1):
        write_output(f"\n[{index}/{len(remaining)}] {claim.query_id}")
        write_output(f"Question: {claim.question}")
        write_output(f"Claim: {claim.claim}")
        write_output("Cited passage(s):")
        for citation in claim.citations:
            write_output(
                f"- {citation.document_id}, page {citation.page_number} "
                f"(chunk {citation.chunk_id}):\n  {citation.text}"
            )

        label = _prompt_label(read_input, write_output)
        if label is None:
            return reviewed, True
        note = ""
        if label != "supported":
            note = read_input(
                "Note (required; why is it not fully supported?): "
            ).strip()
            while not note:
                write_output("Please enter a short reason for this judgment.")
                note = read_input("Note: ").strip()

        record = GroundingAuditRecord(
            query_id=claim.query_id,
            question=claim.question,
            claim=claim.claim,
            citations=claim.citations,
            label=label,
            reviewer=reviewer,
            note=note,
        )
        with output_path.open("a", encoding="utf-8") as output_file:
            output_file.write(record.model_dump_json() + "\n")
            output_file.flush()
        reviewed += 1
        write_output(f"Saved {label} judgment.")
    return reviewed, False


def main(argv: list[str] | None = None) -> int:
    """Review collected claims without generating or suggesting labels."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reviewer", required=True)
    args = parser.parse_args(argv)
    if not args.reviewer.strip():
        parser.error("--reviewer must not be blank.")
    if args.input.resolve() == args.output.resolve():
        parser.error("--output must differ from --input.")
    try:
        claims = _load_collected_claims(args.input)
        reviewed, stopped = review_claims(
            claims,
            output_path=args.output,
            reviewer=args.reviewer.strip(),
        )
    except ValueError as exc:
        parser.error(str(exc))
    if stopped:
        print(f"Stopped after saving {reviewed} new judgment(s). Run again to resume.")
    else:
        print(f"Review complete; saved {reviewed} new judgment(s) to {args.output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
