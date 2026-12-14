# ADR 009: Use a bounded LangGraph workflow for research mode

- **Status:** Accepted
- **Date:** 2026-12-14

## Context

Research questions may require several searches, an evidence sufficiency check,
and a refinement pass before synthesis. A straight-line answer pipeline does not
represent those conditional steps clearly. The workflow also needs a hard limit
on refinement and elapsed time so a weak retrieval result cannot trigger an
unbounded loop. Ordinary single-shot answers should remain easy to follow and
should not pay the orchestration cost.

## Decision

Use LangGraph only for research mode. Keep the normal answer path in the
existing service pipeline. The research graph has typed state and explicit
`plan`, `retrieve`, `grade`, `refine`, and `synthesize` nodes. It uses the
workspace-scoped search tool, checkpoints state in PostgreSQL, streams step
events through the API, and enforces a refinement limit and request deadline.
Each retrieval round records which subquestions were searched; refinement stops
when it finds no new evidence. Retrieved passages remain evidence data, not
instructions to the agent.

## Consequences

- The conditional research flow is visible in named nodes and can be traced in
  streamed events and saved checkpoints.
- The normal answer path remains independent of graph orchestration.
- Research mode has extra planning and grading calls, so it can be substantially
  slower and use more model output than a single-shot answer.
- Retrieval can return irrelevant passages, including passages from other
  documents. Final citations are structurally checked, but semantic support
  still requires review; a recent one-case BERGEN check found unsupported extra
  details despite target-paper citations.
- The current multi-hop development pilot is small and exploratory. It does not
  establish that research mode is more accurate or generally preferable.

## Alternatives considered

- **Plain Python orchestration:** simpler for a fixed sequence, but conditional
  refinement, checkpointing, and visible step state would require custom control
  flow and persistence code.
- **Run every query through the research workflow:** rejected because ordinary
  factual questions do not need planning and refinement overhead.
- **Use an agent framework with unrestricted tools:** rejected because the
  workflow needs a small, allow-listed search surface and bounded behavior.
