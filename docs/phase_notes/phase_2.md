# Phase 2: Ingestion, chunking, and indexing

## What was built

- A 30-paper ACL Anthology manifest and downloader; licence evidence is recorded and PDFs stay in ignored local storage.
- PDF, Markdown, and text parser adapters; page-preserving cleaning; fixed-size, recursive, and sentence-window chunkers with source offsets and stable ids.
- A local Sentence Transformers embedding adapter and SQLite cache, plus ingestion pipeline, PostgreSQL persistence, CLI, and ingestion statistics.
- pypdf was selected after a five-paper parser comparison and documented in ADR 003. The comparison was a limited extraction and timing check, not a full quality study.

## Verification and limitations

The devlog records all 30 papers downloaded with zero failures, pypdf extracting the sample DPR paper as 13 pages, and a later DPR ingestion producing 181 fixed-size chunks. The embedding adapter returned normalized 384-dimensional vectors on CPU. Parser spacing and table extraction were not exhaustively evaluated; chunk sizes are provisional. There is no background ingestion job API yet.

## Interview questions

1. **Why preserve character offsets?** They connect chunks back to source spans and support citations and evidence labels.
2. **Why stable chunk ids?** Repeated ingestion can identify equivalent content and make results reproducible.
3. **Why cache embeddings by input hash?** It avoids recomputing vectors for unchanged text without caching source content.
4. **Why three chunkers?** Their retrieval trade-offs can be compared using the same evidence labels.
5. **Why choose pypdf?** The small comparison favored its readable spacing and throughput, but it does not establish universal parser superiority.
