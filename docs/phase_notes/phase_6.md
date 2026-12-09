# Phase 6: Observability, prompts, and budgets

## What was built

- OpenTelemetry instrumentation records request and pipeline spans, model and prompt identifiers, durations, and available token counts.
- Prompts are versioned in code; Ollama generation has configurable output limits and a daily output-token guard.
- Structured logs include request identifiers and avoid logging document content by default.

## Verification and limitations

Local traces captured generation latency and token-use attributes during real answer and research requests. The token guard is process-local, not a distributed quota; the comparison pilot did not capture token totals or estimated monetary cost. A complete externally exported trace for every stage and a cost-per-query report remain follow-up work. Local Ollama usage should not be presented as hosted-model dollar cost.

## Interview questions

1. **Why trace pipeline stages?** It helps locate latency and failures across retrieval, generation, and orchestration.
2. **Why attach prompt versions?** Results can be tied to the exact instruction template used for a run.
3. **What do token attributes tell us?** They support usage and output-budget analysis, but do not alone provide hosted API cost.
4. **What is the daily guard’s limitation?** It is process-local, so multiple workers do not share one quota.
5. **Why avoid logging document content?** It reduces accidental exposure of private source material in logs.
