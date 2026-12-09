# Phase 5: Retrieval ablations

## What was built

- BM25, dense retrieval, reciprocal-rank fusion, optional cross-encoder reranking, and three chunking strategies are compared in the same retrieval evaluator.
- `docs/experiments/ablation_study.md` records paired bootstrap intervals, latency, dataset size, configuration, and held-out confirmation. ADR 008 keeps BM25 as the default.

## Findings and limitations

On 56 verified answerable dev questions, reranking BM25's top 30 improved the reported ranking metrics across chunk strategies, while raising warm median retrieval latency from roughly 4–9 ms to 477–510 ms. The 18-answerable-question held-out comparison did not confirm a gain: its MRR, nDCG, and Recall intervals included zero. Dense RRF under the tested settings did not reliably improve on BM25 and added latency. These results support keeping the simpler BM25 default; they do not prove reranking or dense fusion can never help. The RRF constant and embedding model comparison are not exhaustive.

## Interview questions

1. **Why keep BM25 as default despite dev reranker gains?** The held-out sample did not confirm those gains, and reranking adds substantial latency.
2. **What is reciprocal-rank fusion?** It combines ranked lists by summing rank-based contributions, so score scales need not match.
3. **Why compare paired intervals?** Each method sees the same questions, so paired resampling estimates uncertainty in per-case differences.
4. **What did dense fusion show?** In the tested configuration it did not reliably beat BM25 and increased latency.
5. **Why avoid tuning on test?** Repeated choices based on test outcomes leak information and make final performance optimistic.
