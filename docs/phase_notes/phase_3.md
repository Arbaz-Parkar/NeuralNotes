# Phase 3: Baseline RAG service

## What was built

- A FastAPI service with workspace-scoped `/v1/search` and `/v1/answer` endpoints.
- BM25 retrieval, grounded-answer Pydantic models, claim-level citations, and citation resolution restricted to retrieved passages.
- A local Ollama generation adapter with versioned prompts, output limits, and a deterministic fake provider for tests.

## Verification and limitations

The API and generation unit tests have been exercised in the project test suite; the user also verified a real `/v1/answer` response against the DPR paper. Citation ids are structurally checked, but the check does not prove semantic support. BM25 is the active answer path; the full planned provider matrix, response cache, automatic retry-on-invalid-citation flow, and document-upload/job endpoints are not complete.

## Interview questions

1. **What makes this RAG?** Retrieval supplies source passages to generation, and the answer returns claims linked to those passages.
2. **What does citation validation guarantee?** Only that citations refer to retrieved passages; it does not establish entailment.
3. **Why use a provider interface?** It lets tests substitute a fake model and keeps generation logic less tied to Ollama.
4. **Why structured output?** A validated schema makes claims and citations easier to check and return consistently.
5. **What is the current retrieval limitation?** The answer endpoint uses workspace-filtered BM25; the broader dense/hybrid setup is evaluated separately.
