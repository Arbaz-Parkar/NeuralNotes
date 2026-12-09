# Phase 4: Evaluation harness

## What was built

- A JSONL golden dataset with verified development and held-out test cases, including answerable and unanswerable questions. Evidence uses document/page character spans so chunking can change without relabeling the source evidence.
- Evaluation code maps evidence spans to chunks and computes Precision, Recall, HitRate, reciprocal rank, and nDCG, with seeded bootstrap intervals for retrieval reports and paired comparisons.
- Grounding-review tools support manual claim and answer labels.

## Verification and limitations

The committed dataset has 56 answerable dev and 18 answerable test cases, plus six unanswerable cases in each split. Retrieval comparisons use the dev set for exploration and hold out test results. A separate manual review pilot labeled 40 claims across 18 answers; one reviewer cannot establish inter-rater agreement. The planned adversarial suite, paraphrase/consistency evaluation, broad generation metrics, calibrated LLM judge, and replay cache are incomplete. Results from this small corpus are exploratory.

## Interview questions

1. **Why store evidence spans instead of chunk ids?** Chunk ids change with chunking; source spans remain tied to the document.
2. **Why separate dev and test?** Dev supports iteration; test is reserved for a final check after choices are fixed.
3. **What does Recall@k measure?** Whether relevant evidence appears among the first k retrieved results.
4. **Why bootstrap?** It estimates uncertainty in a metric difference by resampling evaluation cases.
5. **Why is the human review pilot limited?** It has one reviewer and a small sample, so it cannot estimate reviewer agreement or broad quality.
