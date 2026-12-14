# Phase 7 — Research tools foundation

## What changed

Added a workspace-scoped retrieval tool layer and a typed LangGraph workflow in `neuralnotes.research`:

- `search_notes` validates the query and result limit, searches the workspace BM25 snapshot, and returns ranked passages with source coordinates.
- `read_passage` fetches one chunk only from the requested workspace and returns `None` when it is not visible there.
- Both tools return source-aware passage data without exposing embeddings or database rows. This gives a future graph and MCP adapter a shared allow-listed interface.
- `build_research_graph` plans subquestions, retrieves for each, grades evidence sufficiency, refines within a hard limit, and synthesizes an answer with citations checked against collected passages.
- Added `OllamaResearchCallbacks` for structured planning, evidence grading, and refinement, plus synthesis through the existing grounded-answer adapter. Calls use JSON Schema output, bounded output tokens, the daily token budget, and a versioned research prompt. The callback set is injectable so graph tests do not require a running model.
- Added `POST /v1/research` as a server-sent-events endpoint. Progress events contain step names and counts, not passage text; the final result event contains the citation-bearing answer. Provider failures are sent as a terminal error event because the HTTP response has already started streaming.
- Research graphs now use PostgreSQL-backed LangGraph checkpoints. The checkpointer is initialized lazily on the first research request, creates its tables with `setup()`, and closes with the API lifespan. Each run receives a unique `thread_id`, returned in `X-Research-Thread-ID`.
- LangGraph strict MessagePack deserialization is enabled before graph imports so PostgreSQL checkpoint data is restricted to approved types.
- Each research request now has a configurable 300-second wall-clock deadline (`NEURALNOTES_RESEARCH_TIMEOUT_SECONDS`). Planning, grading, refinement, and synthesis calls are capped by the remaining time; an exhausted run emits a terminal SSE error with status 504. This is an application workflow deadline, while the per-call Ollama timeout remains an additional upper bound.
- Real local-model validation succeeded for single-shot answers and completed five research-versus-answer development pairs. In this small manual pilot, research was substantially slower and sometimes mixed evidence across documents; see `docs/experiments/research_vs_answer_pilot.md`. The result is exploratory, token use was not saved, and the research path still needs source-mixing investigation.
- Research SSE retrieval events include per-subquestion hit provenance (round, hit count, chunk id, document id, and score) without passage text, to help locate cross-document evidence before synthesis. The graph skips already-searched questions and stops refining after a later retrieval round adds no new evidence.
- A targeted BERGEN diagnostic after the `research-v2` prompt and graph changes retrieved evidence from the target paper only and stopped after a refinement added no new chunks. The answer stayed on topic but did not fully spell out the inconsistent-benchmarking problem; one case does not demonstrate a general quality improvement.
- LangGraph 1.2.24 and `langgraph-checkpoint-postgres` 3.2.1 were installed and their imports verified before pinning them in `pyproject.toml`.

## Why and trade-offs

The research graph and MCP server should reuse the same narrow functions instead of implementing separate database access paths. The graph uses dependency-injected model operations so its control flow can be tested independently of Ollama. Checkpoints use the existing PostgreSQL database, while startup remains independent of database availability until a research run requests durable state. BM25 snapshots are rebuilt for each search, matching the existing `/v1/search` behavior and its current freshness trade-off.

## Validation

The full suite passed: 316 tests, 86.07% coverage. Ruff formatting passed; lint found one overlong SSE assertion in `test_api.py`, now split across lines. Rerun lint and format before committing the endpoint.

```powershell
.\.venv\Scripts\ruff.exe format src\neuralnotes\research tests\unit\test_research_tools.py
.\.venv\Scripts\ruff.exe check src\neuralnotes\research tests\unit\test_research_tools.py tests\unit\test_research_graph.py
.\.venv\Scripts\python.exe -m pytest
```

References: [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api), [LangGraph streaming](https://docs.langchain.com/oss/python/langgraph/streaming), and [Ollama structured outputs](https://github.com/ollama/ollama/blob/main/docs/api.md#structured-outputs).

## MCP retrieval server

- Added `neuralnotes.research.mcp_server`, an MCP v2 stdio server exposing `search_workspace_notes` and `read_workspace_passage`.
- Both tools require an explicit workspace UUID and delegate to the existing allow-listed retrieval functions. The database engine is created in the server lifespan and disposed at shutdown; calls use short-lived sessions.
- Added the pinned `mcp==2.0.0` runtime dependency and setup instructions in [the MCP guide](../mcp.md).
- Ruff and the full test suite passed locally: 316 tests, 84.77% coverage. Launching the module entered the stdio read loop; it was stopped with Ctrl+C.
- Verified the MCP server with the Inspector: both tools were listed, workspace note search returned ranked passages, passage reading returned source coordinates, and reading that chunk from another workspace returned `null`.
- Changed tool handlers to use the SDK's unparameterized `Context` type after the Inspector's temporary module loader failed while evaluating the generic context annotation.

## Interview questions

1. **Why keep the tool set small?** A narrow allow-list reduces the actions an agent can take and makes permissions and tests easier to reason about.
2. **How is workspace isolation enforced?** Every database query and BM25 snapshot is built with the supplied workspace id; tests check that another workspace's chunks remain invisible.
3. **Why return source coordinates?** Later answer synthesis can cite the exact retrieved chunk, page, and character range rather than inventing provenance.
4. **Why does `read_passage` return `None`?** A missing or out-of-scope id should reveal no passage content; callers can handle both as unavailable evidence.
5. **Does citation metadata prove a claim is true?** No. It proves only that the cited passage belongs to the retrieved workspace; semantic support still needs evaluation.
