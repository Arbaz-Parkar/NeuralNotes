# Research versus single-shot pilot

**Run date:** 2026-12-09  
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

Across the four complete pairs, mean latency was **35.2 seconds** for
single-shot and **150.3 seconds** for research. Research was about **4.3 times
slower** on this pilot.

## Incomplete fifth pair

The single-shot request for `research-mh-dev-005` was logged at 18.3 seconds,
but its answer was not reviewed. The research request did not reach generation:
the process-local daily output-token guard rejected its reservation at
`8720 > 8192`. No research answer or citation judgment is available for this
case.

## Limits and next step

- The sample has four complete pairs and one incomplete pair.
- The judgments are manual and have one reviewer.
- The script records wall-clock latency and answer/citation payloads, but not
  token usage. Token counts were therefore not compared.
- The questions are a small, locally assembled development slice; the results
  do not establish general answer quality.

Inspect the saved fifth single-shot record, then complete only the missing
research call in a fresh budget window with
`compare_research_dev.ps1 -QueryId research-mh-dev-005 -Mode research`. This
avoids repeating the single-shot call. Keep this report scoped as a development
pilot.
