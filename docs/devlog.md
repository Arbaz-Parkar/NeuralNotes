# Development log

## 2026-12-14

- Added ADR 009 to record the bounded LangGraph research workflow decision, its alternatives, and its grounding and latency trade-offs.

- Continued the Phase 7 research-mode follow-up. Bumped the research prompt to `research-v3`; the planner now preserves the original question's key entity and relationship and may add one close wording variant for retrieval without guessing answer facts. No tests or model calls have been run for this prompt change. Next: run only `research-mh-dev-005` in research mode and inspect the planned queries, retrieved provenance, and citations.
- The `research-v3` diagnostic returned the same two initial subquestions and evidence chunks, then stopped after refinement found no new evidence. A retrieval-only `top_k=10` check ranked the key BERGEN passage second and a supporting inconsistent-setups passage third for a comparison-focused query. The runner now accepts and records `-TopK` (default 1). With `top_k=3`, the v3 answer included the inconsistent-evaluation problem and cited BERGEN; refinement also retrieved one unrelated paper, which was not cited. Manual review of the v3 answer found its first two claims supported and its third over-detailed. The v4 answer's core claims about inconsistent setups, the library, and 500+ experiments are supported, but its citations do not directly support the added "lack of reproducibility" or "wide range of model architectures" details. The synthesis change narrowed one claim but did not remove all unsupported details. This remains a one-case exploratory check. Next: preserve this limitation in the report and commit the reviewed Phase 7 changes; do not present the run as a general quality or latency improvement.

## 2026-12-11 — retrieval follow-up

- A search-only query using the paper's wording ranked the BERGEN passage about inconsistent benchmarking first (score 24.25, page 1). The passage is indexed; the research planner's broad subquestion with `top_k=1` did not retrieve it. This points to query formulation as the remaining issue in this case. No LLM call was made. Next: decide whether to refine research subquestions toward the key entities and relation in the user question, then validate with a focused dev run.

## 2026-12-11

- Completed the fifth pair in the research-versus-single-shot pilot. Single-shot abstained with an empty answer; research answered the central BERGEN question but added unrelated, cross-paper claims. Latency was 18.3 s and 176.7 s, respectively. The five-case means are 31.8 s and 155.6 s; token usage was not captured. Updated `docs/experiments/research_vs_answer_pilot.md`; findings remain exploratory.
- Added per-subquestion retrieval provenance to research SSE retrieval events: retrieval round, subquestion, hit count, and each hit's chunk id, document id, and score. Passage text is omitted. Updated the comparison script to save streamed step events in each JSONL record. Formatting and tests have not yet been run.
- The diagnostic trace showed the planner/refiner introduced unrequested BERGEN metrics and reproducibility questions, retrieving passages from unrelated papers; synthesis was then instructed to answer every added aspect. Bumped the research prompt to `research-v2` and constrained planning, grading, refinement, and synthesis to the original question and named subject. In one rerun, the two planned searches retrieved only the BERGEN paper and the answer stayed on topic, but the grader continued refining and repeated the same evidence.
- Updated the graph to search only newly proposed subquestions and stop after a later retrieval round yields no new chunks. Retrieval SSE events now report the new-evidence count. A diagnostic rerun retrieved only two BERGEN passages and stopped after refinement produced no new evidence; the answer stayed on topic but omitted the benchmarking-inconsistency detail. One case only; the 156.8 s latency is not a performance comparison. Formatting/lint still need confirmation; tests have not been run. Next: review claim-level citations and validate the pending code changes.

## 2026-12-09

- Ran a manual research-versus-single-shot pilot on four verified multi-hop development questions. Mean latency was 35.2 seconds for `/v1/answer` and 150.3 seconds for `/v1/research`; the research outputs also showed source-mixing errors. The fifth research request was stopped by the daily output-token budget (`8720 > 8192`). See `docs/experiments/research_vs_answer_pilot.md`; token usage was not captured, and these results are exploratory.
- Added `-QueryId` and `-Mode` options to `scripts/compare_research_dev.ps1` so the remaining fifth research call can be collected without repeating its single-shot call after the budget resets.

## 2026-12-03

- Started the Phase 7 agent evaluation follow-up. The verified golden set has no `multi_hop` category cases, so the research-versus-single-shot comparison does not yet have a valid subset.
- Prepared five multi-hop development questions by combining existing verified evidence spans. Arbaz inspected the cited source pages, and all five composite questions and answers were confirmed against both spans. Added the cases to `data/evaluation/research_multihop_dev.jsonl` with `verified: true`; the main golden dataset and held-out test split are unchanged.
- Next: compare research with `/v1/answer` on this five-case dev slice, recording correctness, citation support, latency, and token usage. Treat it as a plumbing pilot, not a quality conclusion.
- Next: use this five-case dev slice for a small research-versus-`/v1/answer` comparison, recording correctness, citation support, latency, and token usage. Treat it as a plumbing pilot, not a quality conclusion.

## 2026-12-02

- Added a local MCP v2 stdio server with workspace-scoped search and passage-reading tools, reusing the research retrieval helpers. The pinned SDK import was verified; Ruff passed and the full suite passed with 316 tests and 84.77% coverage.
- Confirmed the server enters its stdio loop when launched as a module; stopping it with Ctrl+C produced the expected interruption traceback.
- Added `docs/mcp.md` with host configuration, database setup, tool arguments, and workspace-isolation behavior.
- Validated both MCP tools through the Inspector. Search returned ranked source passages, reading returned passage text and coordinates, and the same chunk id under another workspace returned `null`. Switched tool signatures to the unparameterized SDK `Context` after the Inspector importer rejected the generic annotation.

## 2026-11-30

- The first real `POST /v1/research` smoke run failed during synthesis. A valid `/v1/answer` run succeeded, while the research trace showed EOF in JSON mid-string, consistent with output truncation. Raised the research synthesis output cap separately to 1,024 tokens by default; ordinary answer generation remains capped at 512. Validation and a repeat local-model run are pending.

- Added PostgreSQL-backed LangGraph checkpoint persistence for research runs, using the existing database URL and lazy pool initialization. Each streamed run has a unique thread id returned in `X-Research-Thread-ID`; the API closes the saver pool at shutdown.
- Enabled strict LangGraph MessagePack deserialization before graph imports to limit checkpoint reconstruction to approved types.
- Installed and verified `langgraph-checkpoint-postgres==3.2.1` and `PostgresSaver`; formatting, lint, and test validation are pending.
- Next: run Ruff and the full test suite, then commit the checkpoint integration.

## Weekly review — 2026-11-01

- Started Phase 1 and confirmed the repository needed its application foundation.
- Phase 1 extended into Day 2; the Week 1 target of completing Phases 1–4 by 7 November remains ahead.
- Next: finish the foundation and verify its database, API, and CI pieces.

## 2026-11-02

- Completed Phase 1: local pgvector database, FastAPI health endpoint, and first CI workflow, alongside the package, settings, logging, errors, and quality tooling.
- Verified the database health and pgvector version (`0.8.7`), the health endpoint (`ok`), and CI on Python 3.11 and 3.12.
- Phase 2 decision: use post-2016 ACL Anthology papers for the initial NLP-focused corpus, with an official license check for every manifest entry.
- Blocker: Docker Desktop was initially stopped; started it and completed the database check.
- Expanded the manifest to fifteen paper records, each checked against its official ACL Anthology license statement; no PDFs are committed.
- Next: extend the manifest toward the 30–60 paper corpus, then implement a rate-conscious downloader.

## 2026-11-03

- Added five more license-checked ACL Anthology papers covering active retrieval, RAG best practices, source reliability, RAG reasoning, and robustness; the manifest now contains twenty records and no PDFs.
- Added five additional license-checked papers on long-context comparison, medical RAG, query robustness, scenario-specific evaluation, and faithfulness; the manifest now contains twenty-five records, with no PDFs committed.
- Added five papers on answer attribution, sentence-level citations, citation quality, outdated knowledge, and evidence-based generation; the manifest now reaches the 30-paper minimum, and no PDFs are committed.
- Implemented a CLI downloader that validates manifest licensing and ACL URLs, saves PDFs to ignored local storage, and streams each file safely with request spacing.
- Downloaded all 30 manifest papers locally: 30 downloaded, zero skipped, zero failed; PDFs remain in Git-ignored storage.
- Started the main README with the verified project status, architecture diagram, Windows quick start, and explicit unfinished work; it will be updated as each phase advances.
- Ran the pypdf versus pdfplumber comparison on five papers (84 pages): pypdf extracted 49,567 words in about 7.82 seconds; pdfplumber extracted 24,659 words in about 19.72 seconds. These one-run counts and timings do not determine quality; manual review is pending.
- A screenshot review of the first paper shows pypdf's spacing is readable while pdfplumber's default output joins many words. Added a `pdfplumber` layout-mode variant to distinguish configuration from parser choice.
- Selected pypdf for the initial PDF parser and recorded the limited evidence and trade-offs in ADR 003. The layout-mode result and human review of all five papers remain open follow-up evidence.
- Added the `DocumentParser` protocol, immutable parsed-document/page types, and a pypdf adapter that preserves one-based page numbers and basic title/author metadata.
- Verified the adapter on `2020.emnlp-main.550`: title extracted, 13 pages, 56,093 characters.
- Added the first pure cleaning pass for line endings, horizontal whitespace, and repeated blank lines; page boundaries, line breaks, and hyphenation are preserved.
- Verified the cleaner: 3 unit tests passed, Ruff lint and format passed, and the sample paper remained 13 pages and 56,093 characters after cleaning.
- Added a local audit command that reports repeated top and bottom page lines to an ignored CSV; it does not remove text. Added unit cases for repeated page numbers and margin-line options.
- Ran the cleaning tests: 5 passed. The corpus audit completed and wrote 113 candidate rows to the ignored CSV; manual classification is still needed before any removal rule is considered.
- pypdf printed a fontTools advisory while processing a CFF Type1 font; the audit completed, and no encoding problem has been confirmed.
- Next: review the candidates before implementing any header/footer removal.

## 2026-11-04

- Updated the README with the verified test and audit results: 5 cleaning tests passed and the corpus run produced 113 candidate rows.
- Fixed the Ruff formatting findings in the cleaning module and its tests; lint and format checks still need to be rerun.
- Reviewed the highest-frequency rows and confirmed the first report grouped sequential printed page numbers (47578 onward) as one repeated numeric line.
- Updated the audit to skip numeric-only margin lines and added a regression test; sequential page-number cleanup remains separate.
- Verified the update: 6 cleaning tests passed, Ruff lint and format checks passed, and the corpus audit wrote 81 candidates, down from 113 in the first run.
- The pypdf fontTools advisory appeared again during the audit; processing completed and no text encoding problem has been confirmed.
- Inspected pages 21–25 of the source-reliability paper. The repeated top lines are multi-page table headings and the bottom captions are table content, so they must be preserved.
- Added a conservative cleanup rule for numeric-only final lines: remove them only when their values follow one consistent sequence across at least 80% of pages and at least three pages.
- Added tests for a title page followed by sequential proceedings page numbers and for preserving inconsistent numeric lines. All 8 cleaning tests and both Ruff checks passed.
- Checked pages 1–3 and 35–36 of the 36-page paper: printed page numbers were removed while the last lines of article text remained.
- Committed and pushed the cleanup as `3c86d4b` (`feat: remove verified sequential page footers`).
- Added a standard-library plain-text adapter that decodes UTF-8 and treats each file as one source page while preserving line endings; its focused tests and validation are pending.
- Added a Markdown parser that preserves the source text as one page and extracts the first level-one heading outside fenced code blocks as the title. Focused tests and validation are pending.
- Added cleanup for explicit soft hyphens: a soft hyphen before a line break is removed along with the break, while hard hyphens remain unchanged. A focused test is pending.
- Scanned the 30-paper corpus for hard-hyphen line breaks and found 8,469 occurrences. The sample contains both true word wraps and valid compounds, so no blanket hard-hyphen removal rule was selected.
- Checked dictionary-based options: wordfreq's frequency data is a snapshot through about 2021, while Pyphen bundles dictionaries under multiple licenses. No new lexical dependency was added.
- Added an immutable `Chunk` model with stable content-and-position ids, source offsets, page number, token count, strategy, and optional section path.
- Added a fixed-size chunker with configurable overlap, page-local token spans, and stable ids. It accepts an injected offset tokenizer so token counts can match the selected model later; no production tokenizer is wired yet.
- Ran 36 unit tests across chunk models, chunking, cleaning, and parser adapters; all passed. Ruff found one import-order issue and two formatting differences. The fixes are applied; Ruff and format checks must be rerun.
- Next: rerun Ruff and format, then select the production tokenizer with the embedding model.
- Selected `sentence-transformers/all-MiniLM-L6-v2` as the first local English embedding baseline and pinned `sentence-transformers==6.2.0` in a separate optional dependency extra. This is an initial baseline, not a measured winner.
- Set the fixed-size chunker's provisional defaults to 100 tokens with 20-token overlap, and added a test for those defaults. The size is chosen to leave headroom under the model's 128-token training sequence; tuning belongs in the later evaluation phase.
- Added ADR 004 and README setup instructions for the optional embedding dependency. The model tokenizer and embedding adapter are not implemented yet; CPU/GPU availability still needs to be checked in the user's Windows environment.
- Next: install the optional extra if needed, confirm the package version and CUDA availability, then validate a real tokenizer call.
- Added `HuggingFaceOffsetTokenizer`, which lazily loads the selected model's fast tokenizer and returns checked character spans without adding special tokens or truncating input. Its unit tests use a fake tokenizer and do not download model files; all 10 passed.
- Ran 18 focused tokenizer and chunker tests; all passed. The real tokenizer loaded with Sentence Transformers 6.2.0 and returned character spans.
- The Windows environment reported `torch.cuda.is_available() == False`, so the tokenizer check used CPU. GPU acceleration is not required for the adapter, and the embedding implementation can use CPU for now.
- Ruff found two line-length issues in the adapter. The fixes are applied; lint and format checks need to be rerun.
- Next: rerun Ruff and format, then implement the sentence-transformer embedding adapter.
- Added an `EmbeddingModel` protocol and a lazy Sentence Transformers adapter for document batches and query vectors. It returns normalized vectors and checks their count, dimension, finite values, and unit length. Fake-model unit tests are in place; focused validation is pending.
- Next: run the embedding adapter tests and Ruff, then make a real model call on a few sample texts before starting database storage.
- Verified the real adapter on CPU: one document vector and one query vector each had 384 dimensions and a norm of 1.0. Sentence Transformers emitted a deprecation warning for the prior dimension accessor; updated the adapter to the documented `get_embedding_dimension()` method.
- The 14 embedding adapter tests passed. Ruff found one line-length/format issue; the fix is applied and lint/format checks need a rerun.

## 2026-11-05

- Added a `Chunker` protocol so ingestion can depend on the chunking interface rather than a specific strategy.
- Added `DocumentIngestionPipeline.prepare`, an in-memory path that parses one source file, applies the existing cleaner, generates page-aware chunks, embeds the chunk texts, and returns metadata with each chunk/vector pair.
- The preparation result is deliberately not persisted yet; a focused fake-adapter test suite is pending before connecting this path to PostgreSQL.
- Next: run the pipeline tests and Ruff, then exercise the pipeline on one local paper before designing database persistence.
- Added the database URL to environment-backed settings and `.env.example`, with SQLAlchemy 2.1.8 and Psycopg 3.3.8 as runtime dependencies.
- Added a lazy SQLAlchemy engine factory and a `SELECT 1` connectivity helper. SQLite unit coverage uses an in-memory database; the local Docker PostgreSQL connection check is pending.
- Next: install the database dependencies, run settings/database tests and Ruff, and verify the connection against the local pgvector container.
- Added SQLAlchemy `Workspace` and `Document` models with workspace-scoped keys, source hashes, and the ACL license evidence fields.
- Added Alembic 1.20.1 configuration and the initial migration for the workspace and document tables. Migration execution against the local PostgreSQL container is pending.
- Added `Chunk` persistence with workspace/document ownership, source offsets, page and strategy metadata, and a 384-dimensional pgvector embedding.
- Added the pinned `pgvector` 0.5.1 Python adapter dependency and an Alembic migration that enables the vector extension and creates a cosine HNSW index. The database migration has not yet been run locally.
- Recorded the vector storage decision and the fixed model dimension in ADR 007; updated the README status and architecture references.
- Validation found a SQLAlchemy helper name collision in the model class, then exposed one remaining old helper reference in the document status default and an import-order issue. The migration stopped before the chunk migration, leaving the already-created workspace and document tables intact. Updated both server defaults to use the explicit `sql_text` alias and followed Ruff's import layout.
- Next: rerun the model tests and Ruff, apply the chunk migration locally, and inspect the chunk table and cosine HNSW index.
- Added a reusable SQLAlchemy session factory and a persistence adapter that hashes source files, saves document/license metadata with embedded chunks, validates vector dimensions, and replaces chunks on repeated imports within the caller's transaction.
- Added SQLite-backed tests for document/chunk persistence, repeat-import behavior, embedding dimension checks, and transactional sessions. Focused validation is pending.
- Next: run the database and ingestion persistence tests with Ruff, then verify a prepared local paper can be written to PostgreSQL.

## 2026-11-06

- Added a one-paper ingestion command that looks up an ACL ID in the verified manifest, processes its local PDF with the selected parser, tokenizer, chunker, and embedder, creates a default workspace when needed, and persists metadata and vectors in a single transaction.
- Added CLI tests for persistence metadata, workspace creation, missing manifest IDs, missing local PDFs, and command failure reporting. The focused CLI, persistence, pipeline, and database tests passed: 12 total.
- Updated the README with the command, local prerequisites, default workspace behavior, and the remaining Phase 2 work.
- Applied the Alembic migrations and ingested `2020.emnlp-main.550` into the default local workspace. PostgreSQL reported the document as `ready` with 181 chunks across 13 pages.
- Ruff found one unused `func` import in the CLI test file. Removed it; rerun lint and formatting checks before committing.
- Sentence Transformers logged that CPU was selected. The 1,026-token warning came from tokenizing a full PDF page to compute character offsets; the pipeline embeds bounded chunks instead.
- Reran the single-paper CLI step's remaining Ruff check after removing the unused import and committed it; local PostgreSQL contains the verified 13-page, 181-chunk result.
- Added a recursive chunker that prefers paragraph, line, sentence, and whitespace boundaries while keeping token limits, overlap, page provenance, and stable ids.
- Added focused tests for structural boundaries, token-limit fallback, overlap, page separation, deterministic ids, and option validation. All 25 focused tests passed and Ruff lint passed.
- Ruff format check identified one test line to reformat. Applied the fix, reran formatting checks successfully, and committed the chunker as `6a92486` (`feat: add paragraph-aware recursive chunking`).
- Added `SentenceWindowChunker` to form sentence-centered chunks with neighboring sentence context, a token cap, and a deterministic punctuation-based boundary heuristic.
- Added tests for neighbor expansion, token limits, long-sentence splitting, common abbreviations, page boundaries, stable ids, and invalid options. The focused tests and Ruff checks passed, and the change was committed as `b85129d` (`feat: add sentence-window chunking`).
- Added a SQLite embedding cache keyed by model name, embedding role, and SHA-256 of input text. Document and query embeddings use separate keys so model-specific encoding routes are not mixed.
- Wrapped the CLI's sentence-transformer adapter with the cache. Cache files are written under the existing Git-ignored `data/cache/` directory; raw text is not stored.
- Added tests for duplicate inputs, order preservation, cross-process reuse, model separation, document/query separation, and corrupt entries. The cache change was committed as `90198cf` (`feat: cache embeddings by content hash`).
- Added batch manifest ingestion with a single reused parser/embedding pipeline, cache, and database engine. Papers are processed sequentially and committed separately; a failed paper is reported without rolling back earlier imports.
- Extended the CLI to accept repeated `--paper-id` arguments or `--all`, and documented the batch workflow.
- Added tests for ordered multi-paper ingestion, continued processing after a missing PDF, per-document database results, invalid selections, and batch failure exit codes. The first test run exposed identical fixture bytes for distinct papers; after correcting that fixture, all 19 focused tests passed, Ruff lint passed, and all 60 files passed the format check.
- The first batch test run exposed a fixture issue: two sample PDFs had identical bytes, so the intended workspace duplicate-source guard rejected the second import. Updated the fixture to use distinct bytes and applied Ruff's import/format fixes.
- Smoke-tested two manifest papers against local PostgreSQL: 2020.emnlp-main.550 was stored as 13 pages and 181 chunks; 2024.emnlp-main.845 as 19 pages and 243 chunks. The batch completed with 2 successes, 0 failures, and 424 chunks.
- Sentence Transformers selected CPU. Its 1,026-token warning came from offset-tokenizing a complete page; the embedding pipeline processed bounded chunks and completed successfully.
- Next: commit batch manifest ingestion, then begin the BM25 retrieval index.

## 2026-11-07

- Confirmed batch manifest ingestion was committed as `3be62d5` and pushed.
- Added an in-memory BM25 index over source-aware chunks. It builds term-frequency postings, applies the BM25 length and inverse-document-frequency formula, and uses a min-heap for deterministic top-k results.
- Added focused unit tests for the scoring formula, case-insensitive tokenization, tie ordering, top-k limits, and invalid input. All 14 focused tests passed; after removing one unused import and applying Ruff's formatting suggestions, committed as `978e2f0` (`feat: add in-memory BM25 retrieval index`).
- Added `docs/complexity_notes.md` with the BM25 formula, complexity estimates, limitations, and the workspace-scoping requirement.
- Added a SQLAlchemy adapter that loads chunks using a workspace-id filter and builds a deterministic in-memory BM25 snapshot. Added SQLite tests for workspace isolation and an empty workspace; validation is pending.
- The combined BM25 and database-adapter test run passed all 16 tests, and all 62 files passed the format check. Ruff found an import-order issue in the adapter test; applied Ruff's suggested import layout, with lint rerun pending.
- Committed and pushed the workspace-scoped BM25 adapter as `3ae63a6` (`feat: build workspace-scoped BM25 indexes`).
- Added `POST /v1/search`, a retrieval-only endpoint that validates query length and top-k bounds, opens a request-scoped database session, filters chunks by workspace, and returns source passages with page/character provenance and BM25 scores.
- Added API tests for workspace isolation and blank-query validation. The focused API, adapter, and BM25 suite passed all 19 tests. Ruff found one import-order issue and one formatter suggestion; both fixes are applied, with lint and format reruns pending.
- Committed and pushed the search API as `d1633b8` (`feat: add workspace-scoped BM25 search API`).
- Expanded the ingestion CLI to select fixed-size, recursive, or sentence-window chunking for both single-paper and batch runs. Fixed-size remains the default; comparative runs should use separate workspace ids so later imports do not replace earlier strategy results.
- Added a workspace-scoped ingestion statistics command that reports ready documents, chunk counts by strategy, and the token-count distribution. It can print Markdown or write a report file.
- Added strategy-selection and statistics tests. The focused ingestion, batch, and statistics suites passed all 14 tests.
- Smoke-tested the 13-page DPR paper in separate workspaces: 195 recursive chunks and 471 sentence-window chunks. The existing fixed-size workspace contains 181 chunks. Generated one Markdown statistics report for each strategy workspace.
- Ruff found an import-order issue in `test_ingestion_cli.py` and one formatting change in `stats.py`; both fixes are applied, with Ruff reruns pending.
- Next: rerun Ruff checks, commit the selectable chunking and statistics milestone, then smoke-test the BM25 search API against the local workspaces.

## 2026-11-08

- Confirmed the selectable chunking and statistics milestone was committed as `6e0e7b2`.
- Followed the project phase order: started Phase 4 retrieval evaluation foundations before treating chunking or search smoke checks as comparisons.
- Added pure functions for Precision@k, Recall@k, HitRate@k, ReciprocalRank@k, and binary nDCG@k, plus known-answer tests. All 12 focused tests and Ruff checks passed; committed as `13ef3ad` (`feat: add retrieval ranking metrics`). No retrieval-quality results are reported.
- Added `docs/evaluation.md` to define metric behavior and document what the benchmark harness still needs, including verified span-based relevance labels, split discipline, aggregation, and uncertainty intervals.
- Added a Pydantic JSONL case schema with explicit answerability, category, dev/test split, reference answer, page-local character evidence spans, and a verification flag. The loader rejects malformed/duplicate ids and returns only verified cases from the selected split.
- Added document/page/span-to-chunk relevance mapping and a callback-based evaluator that reports per-query and macro-averaged ranking metrics at configurable cutoffs. Unanswerable cases are counted separately and excluded from ranking averages; missing chunk matches for verified answerable labels fail loudly.
- Added tests for case validation and loading, evidence overlap, split guards, and metric aggregation. All 21 evaluator and metrics tests passed; Ruff fixes were applied and committed in `1b8c4a5` (`feat: add evidence-based retrieval evaluator`).
- Updated the evaluation notes and README to clarify that the JSON example is unverified, generated chunk counts are smoke observations, and a verified golden set or quality findings do not exist yet.
- Added a scoped database loader for source-aware workspace chunks and refactored the BM25 adapter to use it.
- Added a BM25 evaluation CLI that selects one verified dataset split and one workspace, then writes a timestamped JSON run record and Markdown summary with configuration, aggregate metrics, and per-query values.
- Added CLI/report tests and database loader coverage. All 29 focused tests passed and formatting passed; after fixing the final import-order finding, lint passed and the milestone was committed as `871e17e` (`feat: add versioned BM25 evaluation reports`).
- Documented the PowerShell command and made the absent manually verified dataset explicit; there is still no benchmark result to report.
- Week 1 review (1–7 November): completed the foundation, paper corpus, parsing/cleaning, chunking, embeddings, persistence, ingestion CLI, initial BM25 core and API, and chunking statistics. Phase 4 is behind its original schedule: basic ranking metrics and a BM25 evaluator now exist, but there are no verified golden questions, uncertainty intervals, baseline report, or CI regression fixture. Week 2 will finish the evaluation harness before Phase 5 comparisons; scope should stay focused on the P0 path.
- Added a local source-page inspector that uses the manifest, pypdf parser, and cleaner, and displays page-local character offsets in the same coordinate system as stored chunks. Extracted text is printed to the terminal only.
- Added tests for line ranges and empty pages, plus a labeling guide covering evidence verification, question categories, answerability, and dev/test split discipline. Both inspector tests passed and Ruff checks passed before commit `3048875`.
- Visually checked the DPR paper's first page against the inspector output. Added one verified development question with a paraphrased answer and a page-local evidence span; the row contains no copied source passage.
- Added a regression test that loads the committed DPR cases, checks their verified flags, and confirms the pilot evidence span.
- Checked the four follow-up candidate claims against the supplied PDF screenshot and exact inspector offsets. Promoted the supported cases into the verified development JSONL; five verified questions now cover the first page of one paper. This remains a small pilot, not a benchmark.
- Added a dependency-free, seeded percentile bootstrap interval for per-query metric means and a paired bootstrap interval for candidate-minus-baseline differences.
- Integrated bootstrap intervals into JSON and Markdown evaluation reports and added CLI options for confidence level, resample count, and seed. The report calls out that a one-query interval is degenerate and not useful for comparison.
- Added known-answer, reproducibility, paired-size, and invalid-input tests for bootstrap statistics, plus report assertions for recorded interval configuration. All 38 focused tests passed and Ruff checks passed before commit `8d1f9c8`.
- Added a paired-report comparison CLI that joins per-query scores by query id, enforces matching dataset version/split/cutoffs/query sets, and writes candidate-minus-baseline intervals as JSON and Markdown.
- Added tests for paired differences, mismatch rejection, report output, and CLI execution. All 45 tests passed; after Ruff fixes, the comparison was committed as `287c0eb`.
- Next: validate the five verified JSONL rows and run the BM25 evaluator as a plumbing smoke check only. Do not draw retrieval-quality conclusions from this small single-paper pilot.
- Added a local source-page inspector that uses the manifest, pypdf parser, and cleaner, and displays page-local character offsets in the same coordinate system as stored chunks. Extracted text is printed to the terminal only.
- Added tests for line ranges and empty pages, plus a labeling guide covering evidence verification, question categories, answerability, and dev/test split discipline. Validation is pending.
- Ran the BM25 evaluator against the five verified DPR development questions in the fixed-size, recursive, and sentence-window workspaces. All three runs wrote versioned JSON and Markdown reports.
- The first paired comparisons exposed a report-schema mismatch: current reports include `relevant_chunk_count`, which the comparison input rejected. Updated the reader to accept this optional field for compatibility with older report records. The comparison tests passed (7), and Ruff lint and formatting checks passed.
- Reran both paired comparisons successfully. On this five-query smoke sample, Recall@k and HitRate@k were unchanged; MRR and nDCG differences were small and uncertain. These results confirm evaluation and pairing plumbing only; they do not support choosing a chunking strategy. Generated reports remain local and ignored.
- Next: expand the manually verified evaluation set across additional papers, keeping dev and held-out test questions separated before interpreting strategy comparisons.

## 2026-11-10

- Resumed Phase 4 evaluation work after a break. Confirmed the report compatibility fix and pilot comparison documentation were committed as `4922365`.
- Inspected page 1 of `2024.emnlp-main.845` with the source inspector. Added six verified development questions with page-local evidence spans covering retrieval-unit examples, proposition definition, retrieval findings, downstream QA findings, and the paper's two research questions.
- Expanded the committed pilot from five DPR questions to eleven questions across two papers. Updated the dataset regression test and evaluation documentation; the pilot remains too small and narrow for retrieval-quality conclusions.
- The focused dataset, runner, and comparison tests passed, along with Ruff lint and format checks. Added the Dense X Retrieval paper to the recursive and sentence-window workspaces (261 and 660 chunks, respectively); the fixed-size workspace already contained it.
- Ran the v0.2, 11-case evaluation in all three workspaces and completed both paired comparisons. Recall@k and HitRate@k were unchanged. At k=5, recursive versus fixed-size had +0.1061 MRR and +0.0790 nDCG; sentence-window versus fixed-size had +0.1061 MRR and +0.0742 nDCG. Intervals touch zero or, for sentence-window Precision@5, span zero. This two-paper development smoke set is still too small to select a strategy.
- Added seven verified development questions from page 1 of `2024.findings-emnlp.678` (R2AG), using the inspector's page-local offsets. The pilot now has 18 cases across three papers; the dataset regression test and labeling/evaluation notes were updated.
- The v0.2 comparisons remain historical results from the 11-case, two-paper dataset. R2AG still needs to be ingested into every strategy workspace before the expanded 18-case set can be compared.
- The focused dataset, runner, and comparison tests plus Ruff checks passed. Ingested R2AG into all three workspaces: 184 fixed-size, 200 recursive, and 496 sentence-window chunks.
- Ran all 18 development cases as v0.3 and completed both paired comparisons. Recursive showed small Recall@10 and Recall@20 increases over fixed-size while MRR differences were near zero. Sentence-window had lower Recall@5 and Recall@20 in this sample; MRR and nDCG intervals included zero. Since labels cover only first pages of three papers and contain no unanswerable or held-out test questions, these results are exploratory, not a general quality conclusion.
- Updated the evaluation notes with the v0.3 results. Expanded the labeling batch using BERGEN page 1, RAGAs page 1, and Dense X Retrieval page 2. Added 17 checked development cases, bringing the dataset to 35 cases across five papers and multiple pages.
- Updated the dataset regression test, README, and evaluation/labeling notes. The expanded 35-case dataset tests and Ruff checks passed.
- Ingested BERGEN and RAGAs into all three workspaces: fixed-size produced 353 and 109 chunks; recursive produced 393 and 116; sentence-window produced 792 and 304.
- Ran v0.4 evaluation and paired comparisons on all 35 answerable development cases. Sentence-window had higher precision at k=5/10/20 but lower Recall@20 than fixed-size; its MRR and nDCG intervals included zero. Recursive's MRR and nDCG intervals also included zero. Results are limited to five papers and six inspected pages, with no unanswerable or held-out test questions.
- Updated the evaluation notes with v0.4 results. Next: add unanswerable cases and develop a held-out split while continuing to expand the verified question set.

## 2026-11-15

- Resumed Phase 5 retrieval ablations after a short break. Added dense cosine retrieval over stored workspace embeddings and reciprocal rank fusion, then exposed BM25 and hybrid modes in the evaluation CLI. Added optional cross-encoder reranking over a bounded candidate pool and warm-model per-query latency reporting.
- Focused retrieval and evaluation checks passed after correcting the reranker test fake's batch-size expectation and applying Ruff's formatting suggestions.
- On the 56-query dev split, cross-encoder reranking improved MRR@10, nDCG@10, and Recall@10 for all three chunking strategies. Paired 95% intervals were above zero for these within-strategy comparisons. Warm-model p50 latency rose from 4–9 ms with BM25 to 477–510 ms with BM25 reranking.
- Dense RRF alone underperformed BM25 for the tested constant (60) and embedding model. Hybrid reranking had no clear advantage over BM25 reranking for fixed-size or sentence-window chunks; recursive hybrid reranking was lower on MRR and nDCG in paired dev comparisons.
- Confirmed the fixed-size BM25-reranker candidate once on the 18 answerable test queries. At k=10, candidate-minus-baseline MRR was -0.0295 (95% CI [-0.1235, +0.0538]), nDCG was -0.0261 ([-0.1002, +0.0473]), and recall was -0.0278 ([-0.1667, +0.0833]). All intervals include zero; this small test does not confirm a gain. No tuning was performed on test.
- Added `docs/experiments/ablation_study.md` with the measured retrieval results, latency trade-offs, held-out confirmation, and remaining Phase 5 work. Recommendation: keep BM25 as the default and leave cross-encoder reranking optional.
- Added dense-only retrieval to the evaluation CLI so embedding models can be compared without BM25 fusion. In the 56-query dev comparison, BGE improved MRR@10 (+0.0738), nDCG@10 (+0.0946), and Recall@10 (+0.1875); all paired intervals were above zero. Keep MiniLM as the default pending a clean dense-only held-out confirmation. The earlier hybrid test comparison was inconclusive and should not be reused to select between dense models.
- BM25 pseudo-relevance query expansion was evaluated on dev (56 paired queries, 5 feedback chunks, up to 5 terms). Point estimates decreased for MRR@10, nDCG@10, and Recall@10; intervals included zero. Keep it optional and do not enable it by default.
- BM25 and RRF dev sweeps (`dpr-pilot-v0.11`, 56 paired queries) did not show a consistent gain over BM25 `k1=1.5`, `b=0.75`, or RRF=60. RRF=100 reduced MRR@10 and nDCG@10; RRF=20's small positive differences had intervals crossing zero. Retain the reference values and leave the test split untouched.
- Completed the LangChain Community BM25 comparison (`dpr-pilot-v0.15`, 56 dev queries). At k=10, candidate-minus-NeuralNotes BM25 differences were MRR -0.0146 (95% CI [-0.0748, +0.0458]), nDCG -0.0175 ([-0.0598, +0.0241]), and Recall -0.0357 ([-0.0804, +0.0000]). The intervals include zero; keep the in-house BM25 implementation as the default.
- Updated the Phase 5 ablation report with BGE dense-only, pseudo-relevance feedback, and LangChain baseline results. Dense-only BGE is promising on dev but remains experimental pending a clean held-out comparison; query expansion remains off by default; no test-set tuning was performed.
- Added ADR 008 to record BM25 as the default and retain dense retrieval, hybrid RRF, reranking, pseudo-relevance feedback, and LangChain BM25 as explicit evaluation options. The ADR records the need to expand the verified corpus before making broader quality claims.
- Completed a one-time dense-only BGE versus MiniLM comparison on `dpr-pilot-v0.16` test (18 paired queries). At k=10, BGE differences were MRR +0.1130 (95% CI [-0.0259, +0.2361]), nDCG +0.1384 ([+0.0392, +0.2343]), and Recall +0.1667 ([0.0000, +0.3333]). nDCG's interval is positive; MRR and Recall remain uncertain. Retain MiniLM as the default until the verified benchmark has broader coverage, and do not tune on these test results.
- Day 17 — began Phase 6 with provider-neutral answer-generation contracts. Answers are represented as claims with citations to retrieved chunk ids; the service resolves those ids to source passages and abstains when retrieval supplies no context. This is structural citation validation, not a semantic entailment check. Provider integration, an HTTP endpoint, and generation evaluation remain open.
- Confirmed the local Qwen 3.5 4B model returns schema-constrained JSON for an evidence-supported answer and abstains when the supplied passage does not answer the question. Added an Ollama adapter using the JSON Schema response format, configured the model/base URL/timeout through settings, and exposed `POST /v1/answer` over workspace-scoped BM25 results. Unit coverage and end-to-end validation are pending.
## 2026-11-24

- Generated 20- and 40-claim grounding review files and calibrated two local judge models. Correction: the claim labels in those files were suggested by the assistant and written with a reviewer pseudonym; they were not independently hand-labeled by Arbaz. The reported support rates and judge-agreement scores are workflow outputs, not human evaluation or calibration findings. The `qwen2.5:1.5b` judge predicted `supported` for all 40; `qwen3.5:4b` produced varied labels but missed the apparent unsupported citation mismatch. Do not use either result as human-grounded calibration. Next: obtain genuinely independent human labels before evaluating a judge. See `docs/experiments/answer_grounding_audit.md`.

## 2026-11-29

- Updated the README status and architecture diagram to reflect the committed answer-generation and observability features, remove the duplicate November 24 status block, and distinguish available work from planned work.
- Next: verify the local Jaeger trace path and complete the Phase 6 generation evaluation with independent human labels.

## Weekly review — 2026-11-29

- Phase 6 now has a local Ollama answer endpoint with structural citation checks, versioned answer prompts, request IDs, OpenTelemetry request/retrieval/generation spans, optional local Jaeger export, and a process-local latency/token summary.
- Added a configurable maximum output-token setting for local generation. It bounds generated output; it does not measure electricity use or provide a hosted-model cost estimate.
- The original `pilot-40-dev-review` file still contains assistant-suggested labels. The separate `pilot-40-human-review` file contains Arbaz's human judgments; do not conflate the two files or treat this single-reviewer dev pilot as judge calibration.
- The retrieval evaluation and ablation results remain exploratory on a small corpus; BM25 remains the documented default. No new retrieval-quality claim was established this week.
- Phase 6 acceptance update: generation/API tests passed (288 tests total; 86.13% coverage), and a successful answer request was verified in Jaeger with seven spans. The observed local request took about 1.2 minutes, mostly generation; this is a single-run observation, not a benchmark. Added an interactive grounding reviewer that records human labels incrementally and resumes safely without suggesting judgments. Next: evaluate the human-labeled development sample's semantic support and complete remaining Phase 6 checks before beginning Phase 7.
- Human review pilot (29 November): Arbaz reviewed 40 generated claims across 18 development questions; all 40 were labeled supported, resulting in 18 fully supported answers. This single-reviewer development sample is not held-out evaluation or automated-judge calibration. See `docs/experiments/answer_grounding_audit.md`.

## 2026-11-30

- Added a configurable wall-clock deadline for research requests. Each Ollama call uses the smaller of its per-call timeout and the workflow's remaining time; expired requests emit a terminal SSE timeout event with status 504. Added the 300-second default to `.env.example`.
- Ruff and full-suite validation are pending; strict real-model validation remains next.

- Added a process-local daily output-token budget for Ollama generation. Requests reserve their configured per-request output cap before contacting the model; exhausted budgets return HTTP 429. Successful responses charge reported completion tokens, with the reservation charged when usage is unavailable. The default is 8,192 output tokens per UTC day; setting the limit to 0 disables enforcement. This is a local compute-use guard, not a dollar-cost estimate, and it resets on process restart or UTC midnight.
- Added tests for budget exhaustion before network calls, concurrent reservations, actual-token settlement, settings validation, and the API's 429 response. The full suite passed: 294 tests, 86.24% coverage. Ruff format and lint checks passed after import-order and line-length fixes.
- Began Phase 7 with shared `search_notes` and `read_passage` functions. Search returns ranked, source-aware results; passage reads and searches are scoped to the supplied workspace. Added focused isolation and input-validation tests.
- The first workstation run found that BM25 hits use the source `Chunk.chunk_id` field while database rows use `Chunk.id`; corrected the shared passage conversion to handle both representations. Ruff format and lint passed, all 9 focused tool tests passed, and the full suite passed: 303 tests, 86.36% coverage. The focused-only pytest invocation prints a coverage-threshold warning because the configured threshold applies to the whole suite.
- Verified LangGraph 1.2.24 installs in the project environment and imports `StateGraph`; pinned it in project dependencies. Added a typed research graph with bounded refinement and citation membership validation, keeping planner/grader/refiner/synthesis model callbacks injectable. Graph tests and full validation are pending.
- Added structured Ollama callbacks for research planning, evidence grading, refinement, and final cited synthesis. These calls reuse the daily output-token budget and record token/latency telemetry; prompt text treats retrieved passages as untrusted data. The full suite passed: 313 tests, 86.07% coverage. Ruff format passed; the first lint/commit-hook attempt found an import-order issue, now corrected. Rerun lint before committing.
- Added `POST /v1/research` with SSE step events and a final citation-bearing result. Progress payloads omit passage text; model errors are returned as terminal SSE error events. Added API tests for event shape, citation result, source-text omission from progress, and invalid queries. The full suite passed: 316 tests, 86.07% coverage. Ruff format passed; one overlong SSE assertion failed lint and has been fixed. Rerun Ruff before committing.
- Next: run the focused and full validation commands, then build the LangGraph workflow and its visible research-step endpoint on top of these tools.
