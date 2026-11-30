# Phase 7 — Research tools foundation

## What changed

Added a workspace-scoped retrieval tool layer and a typed LangGraph workflow in `neuralnotes.research`:

- `search_notes` validates the query and result limit, searches the workspace BM25 snapshot, and returns ranked passages with source coordinates.
- `read_passage` fetches one chunk only from the requested workspace and returns `None` when it is not visible there.
- Both tools return source-aware passage data without exposing embeddings or database rows. This gives a future graph and MCP adapter a shared allow-listed interface.
- `build_research_graph` plans subquestions, retrieves for each, grades evidence sufficiency, refines within a hard limit, and synthesizes an answer with citations checked against collected passages.
- The planner, grader, refiner, and synthesizer are injected callbacks. The graph's model integrations, streamed API endpoint, and persistent checkpointing remain future slices.
- LangGraph 1.2.24 was installed and its `StateGraph` import verified before pinning it in `pyproject.toml`.

## Why and trade-offs

The research graph and MCP server should reuse the same narrow functions instead of implementing separate database access paths. The graph uses dependency-injected model operations so its control flow can be tested independently of Ollama. BM25 snapshots are rebuilt for each search, matching the existing `/v1/search` behavior and its current freshness trade-off.

## Validation

The retrieval-tool tests passed with the full suite at 303 tests and 86.36% coverage. New graph tests cover evidence sufficiency, the refinement cap, stalled refinement, citation validation, and configured limits; rerun Ruff and the full suite before committing this graph slice.

```powershell
.\.venv\Scripts\ruff.exe format src\neuralnotes\research tests\unit\test_research_tools.py
.\.venv\Scripts\ruff.exe check src\neuralnotes\research tests\unit\test_research_tools.py tests\unit\test_research_graph.py
.\.venv\Scripts\python.exe -m pytest
```

LangGraph references: [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) and [streaming](https://docs.langchain.com/oss/python/langgraph/streaming).

## Interview questions

1. **Why keep the tool set small?** A narrow allow-list reduces the actions an agent can take and makes permissions and tests easier to reason about.
2. **How is workspace isolation enforced?** Every database query and BM25 snapshot is built with the supplied workspace id; tests check that another workspace's chunks remain invisible.
3. **Why return source coordinates?** Later answer synthesis can cite the exact retrieved chunk, page, and character range rather than inventing provenance.
4. **Why does `read_passage` return `None`?** A missing or out-of-scope id should reveal no passage content; callers can handle both as unavailable evidence.
5. **Does citation metadata prove a claim is true?** No. It proves only that the cited passage belongs to the retrieved workspace; semantic support still needs evaluation.
