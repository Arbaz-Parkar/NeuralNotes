# Research versus single-shot pilot

**Run dates:** 2026-12-09 and 2026-12-11
**Dataset:** `data/evaluation/research_multihop_dev.jsonl`  
**Workspace:** `11111111-1111-4111-8111-111111111111`  
**Retrieval setting:** `top_k=1`

This is a manual, single-reviewer pilot on a five-question development slice. It
is useful for checking workflow behavior, not for drawing broad quality
conclusions. Correctness and citation support were judged against each
question's verified reference answer and source passages.

## Paired results

| Query | Single-shot judgment | Research judgment | Single-shot latency | Research latency |
| --- | --- | --- | ---: | ---: |
| `research-mh-dev-001` | Partial: supported citation for the retrieval improvement, but omitted the dual-encoder learning method. | Partial: included the improvement, but omitted the learning method and added a DPR encoder claim cited to an unrelated R2AG passage. | 26.2 s | 158.0 s |
| `research-mh-dev-002` | Partial: named propositions, passages, and sentences, but omitted documents and the proposition definition. Cited claims were supported. | Correct: covered the requested units and proposition definition with relevant citations; added redundant detail. | 34.9 s | 136.0 s |
| `research-mh-dev-003` | Partial: citations supported the claims, but the answer did not explain why the gap exists or the full R2AG method. | Partial: covered the cause and method, but added an unsupported claim about LLM-Embedder selection, citing a different paper. | 19.9 s | 159.9 s |
| `research-mh-dev-004` | Correct: covered all requested dimensions and the annotation requirement with supporting citations. | Incorrect for this question: substituted metric labels for the requested system-evaluation dimensions, contradicted the reference on avoiding ground-truth annotations, and cited an unrelated paper for counterfactual answers. | 59.7 s | 147.4 s |
| `research-mh-dev-005` | Abstained with an empty answer and no claims, despite the question being answerable from the corpus. | Partial: identified inconsistent RAG benchmarking and BERGEN's reproducible end-to-end library, but added irrelevant claims from other papers. The metrics claim cited `2024.emnlp-main.981`; other claims cited `2025.findings-naacl.157` and were not about BERGEN. | 18.3 s | 176.7 s |

Across all five pairs, mean latency was **31.8 seconds** for single-shot and
**155.6 seconds** for research. Research was about **4.9 times slower** on this
pilot. The fifth single-shot call abstained, while its research counterpart
answered with source-mixing errors.

## Review notes

The fifth single-shot record has `abstained: true`, an empty answer, and no
claims. The fifth research response included the core answer, but also
misattributed retrieval metrics to BERGEN using a citation from another paper,
and introduced unrelated statements about outdated model knowledge and data
construction using citations from other papers. Treat this as a source-mixing
and answer-relevance failure, not as a fully correct answer.

## Limits and next step

- The sample has five verified development questions; it is too small to
  support a broad quality claim.
- The judgments are manual and have one reviewer.
- The script records wall-clock latency and answer/citation payloads, but not
  token usage. Token counts were therefore not compared.
- No confidence intervals were computed for answer correctness or citation
  quality; only simple means and individual case judgments are reported.
- The questions are a locally assembled development slice; the results do not
  establish general answer quality.

The comparison plumbing is complete. A useful follow-up is to investigate why
research synthesis mixes evidence from other documents and to add token usage
to saved comparison records before running a larger, pre-reviewed dev sample.
Keep this report scoped as a development pilot.
