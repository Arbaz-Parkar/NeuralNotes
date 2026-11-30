# Phase 7 — Research tools foundation

## What changed

Added a small, workspace-scoped retrieval tool layer in `neuralnotes.research.tools`:

- `search_notes` validates the query and result limit, searches the workspace BM25 snapshot, and returns ranked passages with source coordinates.
- `read_passage` fetches one chunk only from the requested workspace and returns `None` when it is not visible there.
- Both tools return source-aware passage data without exposing embeddings or database rows. This gives a future graph and MCP adapter a shared allow-listed interface.

## Why and trade-offs

The research graph and MCP server should reuse the same narrow functions instead of implementing separate database access paths. This first slice deliberately leaves orchestration and protocol transport out: it is easier to test the workspace boundary before an agent can call tools. BM25 snapshots are rebuilt for each search, matching the existing `/v1/search` behavior and its current freshness trade-off.

## Validation

Focused tests cover search results and source metadata, workspace isolation for both operations, and invalid query, limit, and chunk id inputs. Ruff format and lint passed; the full suite passed with 303 tests and 86.36% coverage. The focused test file's nine tests passed; its separate invocation reports the repository-wide coverage threshold because it runs only a subset.

```powershell
.\.venv\Scripts\ruff.exe format src\neuralnotes\research tests\unit\test_research_tools.py
.\.venv\Scripts\ruff.exe check src\neuralnotes\research tests\unit\test_research_tools.py
.\.venv\Scripts\python.exe -m pytest tests\unit\test_research_tools.py
.\.venv\Scripts\python.exe -m pytest
```

## Interview questions

1. **Why keep the tool set small?** A narrow allow-list reduces the actions an agent can take and makes permissions and tests easier to reason about.
2. **How is workspace isolation enforced?** Every database query and BM25 snapshot is built with the supplied workspace id; tests check that another workspace's chunks remain invisible.
3. **Why return source coordinates?** Later answer synthesis can cite the exact retrieved chunk, page, and character range rather than inventing provenance.
4. **Why does `read_passage` return `None`?** A missing or out-of-scope id should reveal no passage content; callers can handle both as unavailable evidence.
5. **Does citation metadata prove a claim is true?** No. It proves only that the cited passage belongs to the retrieved workspace; semantic support still needs evaluation.
