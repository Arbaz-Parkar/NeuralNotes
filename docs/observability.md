# Observability

## Local generation token budget

The API reserves the configured maximum output length before each Ollama call.
By default, `NEURALNOTES_OLLAMA_DAILY_OUTPUT_TOKEN_BUDGET` allows 8,192 generated
output tokens per UTC day. If a request's output cap would exceed the remaining
budget, `/v1/answer` returns HTTP 429 without calling Ollama. Successful calls
are charged using Ollama's reported completion-token count; if the count is
missing, the full reservation is charged. Concurrent requests reserve capacity
atomically.

The budget is process-local and resets on API restart or UTC midnight. With
multiple API workers, each worker maintains its own budget, so this is not a
shared production quota. Set the value to `0` to disable the daily limit. This
controls local generation work in output tokens; it does not estimate dollars,
input-token use, electricity, or total hardware cost.

## Per-request generation output limit

Ollama generation is capped at 512 output tokens by default. Configure
`NEURALNOTES_OLLAMA_MAX_OUTPUT_TOKENS` to a value from 1 through 4,096 to change
the cap. The configured daily budget reserves this maximum before a model call.
The per-request cap does not limit retrieved input tokens.

## Recent generation summary

`GET /v1/observability/summary` reports p50 and p95 Ollama request latency and
average input/output tokens from up to the latest 1,000 model calls in the API
process. Values reset when the API restarts. This local diagnostic is not a
durable evaluation result or an estimated monetary cost.

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/v1/observability/summary" |
    ConvertTo-Json -Depth 4
```

The service can export traces to Jaeger over OTLP/HTTP. Local tracing uses the
console exporter when `NEURALNOTES_OTEL_EXPORTER_ENDPOINT` is unset.

## Local request traces

The API creates an OpenTelemetry trace for each HTTP request and exports spans
to the API terminal with the console exporter. `/v1/answer` currently records
request, retrieval, and generation spans. The generation span includes the model
name, active prompt version, abstention result, and claim count. Retrieval spans
record the number of returned passages. The generation span also records Ollama's
input and output token counts plus request and model durations when the response
includes those fields. These local-model measurements do not estimate hardware
or electricity costs.

Every response includes `X-Request-ID` and `X-Trace-ID` headers. The request ID
is used in structured logs; the trace ID identifies the OpenTelemetry trace.
Use the trace ID to match a client response to the span output in the API
terminal.

Install the project dependencies and run the API as usual:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m uvicorn neuralnotes.api:app --reload
```

Set the OTLP endpoint before starting the API to export spans to local Jaeger:

```powershell
docker compose up -d jaeger
$env:NEURALNOTES_OTEL_EXPORTER_ENDPOINT = "http://127.0.0.1:4318/v1/traces"
.\.venv\Scripts\python.exe -m uvicorn neuralnotes.api:app --reload
```

Open `http://127.0.0.1:16686` and search for the `neuralnotes` service. Request
and trace spans do not include query or document text.

## Verified Jaeger trace

On 29 November 2026, a successful `POST /v1/answer` request was found in the
local Jaeger UI by its `X-Trace-ID`. The trace contained seven spans under the
`neuralnotes` service, including the HTTP request, FastAPI endpoint, retrieval,
generation, and response serialization. In this local run, retrieval took
about 614 ms and the full request took about 1.2 minutes; generation accounted
for nearly all of that time. These are observations from one local-model
request, not benchmark latency results.
