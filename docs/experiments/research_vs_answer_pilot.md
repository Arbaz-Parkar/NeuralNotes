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

The comparison plumbing is complete. A targeted prompt revision is now in
place based on this trace; rerun only this development case after validation to
check whether planning stays within scope and retrieval stops adding unrelated
sources. This single-case check will not establish broad quality improvement.
Token usage remains unavailable in the saved comparison records.

## Retrieval trace diagnosis

A diagnostic rerun of `research-mh-dev-005` exposed the source of the observed
mixing. The planner added unrequested questions about BERGEN's metrics and
reproducibility. Those searches retrieved two unrelated papers (`2024.emnlp-
main.981` and `2025.findings-naacl.157`). Refinement added further side topics,
and the grader still marked evidence insufficient after two refinements. The
final synthesis prompt explicitly asked the model to address every search
aspect, allowing it to attribute retrieved facts from other works to BERGEN.
The graph's workspace scoping remained in effect; this was cross-document
retrieval within the same workspace, followed by scope expansion in planning
and synthesis.

The research prompts are now versioned as `research-v2` and tell planning,
grading, refinement, and synthesis to stay within the original question's scope
and named subject. In one diagnostic rerun, the planner produced two focused
questions and all returned hits came from the BERGEN paper. The answer stayed on
topic but did not explicitly explain that inconsistent setups make comparison
and component analysis difficult. The grader still requested two refinements,
which repeated searches and added no new evidence. This is a single-case
diagnostic, not evidence of general quality improvement. The graph now tracks
searched subquestions and stops refining when a later retrieval round adds no
new chunk.

After that control-flow change, another diagnostic rerun retrieved two BERGEN
passages in round one. In round two, it searched only the two new refinement
questions; both returned chunks already in evidence, so the graph reported
`new_evidence_count: 0` and stopped with `no_new_evidence`. The final answer
stayed on the BERGEN topic and contained no claims from the other papers seen
in the earlier run. Claim review confirmed that all three citations point to
BERGEN's paper. The library and 500+ experiments claims are supported, but the
answer does not clearly state that inconsistent setups make comparison and
component impact difficult. With `top_k=1`, retrieval found passages about the
library and experiments but missed the passage that states this problem. This
is one development case; latency was 156.8 seconds, and single-run timings are
not a performance comparison. A retrieval-only query using the terms
"inconsistent benchmarking," "compare RAG approaches," and "impact of each
component" ranked the missing passage first (score 24.25, page 1) at `top_k=10`.
This indicates the passage is indexed and retrievable, while the agent's broad
planner wording did not surface it in its `top_k=1` search. A targeted research
run with `top_k=3` then included the BERGEN page 2 passage about inconsistent
setups and component impact. Its answer stated that inconsistent evaluation
setups prevent systematic comparison and described BERGEN's standardization
library. Manual review of the `research-v4` answer found its core claims about
inconsistent evaluation setups, the standardizing library, and 500+ experiments
supported by the cited passages. Two details remain unsupported by their
attached citations: the claim that the problem includes a lack of reproducibility,
and the claim that BERGEN supports a wide range of model architectures. A
refinement search also retrieved a passage from another paper, which did not
appear in the final citations. The synthesis guidance reduced one earlier
overlong capability list but did not remove all unsupported detail. This is
one development case, not evidence of general improvement.
The run took 111.6 seconds; single-run latency is not a performance comparison.
