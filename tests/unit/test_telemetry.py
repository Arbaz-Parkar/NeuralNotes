"""Tests for process-local model usage summaries."""

from neuralnotes import telemetry


def test_generation_summary_handles_empty_samples_and_percentiles() -> None:
    with telemetry._samples_lock:
        telemetry._generation_samples.clear()

    empty = telemetry.generation_summary()
    assert empty["sample_count"] == 0
    assert empty["generation_latency_p50_ms"] is None
    assert empty["average_input_tokens"] is None

    telemetry.record_generation(20.0, 10, 4)
    telemetry.record_generation(5.0, None, 8)
    summary = telemetry.generation_summary()

    assert summary["sample_count"] == 2
    assert summary["generation_latency_p50_ms"] == 5.0
    assert summary["generation_latency_p95_ms"] == 20.0
    assert summary["average_input_tokens"] == 10.0
    assert summary["average_output_tokens"] == 6.0

    with telemetry._samples_lock:
        telemetry._generation_samples.clear()
