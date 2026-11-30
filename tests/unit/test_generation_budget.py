"""Tests for daily output-token reservations and enforcement."""

import pytest

from neuralnotes.generation.budget import (
    DailyOutputTokenBudget,
    GenerationBudgetExceeded,
)


def test_daily_output_budget_charges_actual_tokens_and_releases_reservations() -> None:
    budget = DailyOutputTokenBudget()

    with budget.reserve(output_token_cap=8, daily_limit=10) as reservation:
        reservation.settle(5)

    # An abandoned request releases its reservation without charging the cap.
    with budget.reserve(output_token_cap=5, daily_limit=10):
        pass

    with pytest.raises(GenerationBudgetExceeded, match="would be exceeded"):
        with budget.reserve(output_token_cap=6, daily_limit=10):
            pytest.fail("over-budget request must not enter the reservation")


def test_daily_output_budget_reserves_capacity_for_concurrent_requests() -> None:
    budget = DailyOutputTokenBudget()

    with budget.reserve(output_token_cap=7, daily_limit=10):
        with pytest.raises(GenerationBudgetExceeded):
            with budget.reserve(output_token_cap=4, daily_limit=10):
                pytest.fail("concurrent reservation must respect held capacity")

    with budget.reserve(output_token_cap=10, daily_limit=10):
        pass


def test_zero_daily_budget_disables_enforcement() -> None:
    budget = DailyOutputTokenBudget()

    with budget.reserve(output_token_cap=100, daily_limit=0):
        with budget.reserve(output_token_cap=100, daily_limit=0):
            pass


def test_ollama_generator_blocks_before_network_call_when_budget_is_exceeded(
    monkeypatch,
) -> None:
    from neuralnotes.generation.ollama import OllamaAnswerGenerator

    budget = DailyOutputTokenBudget()
    called = False

    def forbidden_urlopen(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("the model must not be called after budget rejection")

    monkeypatch.setattr("neuralnotes.generation.ollama.urlopen", forbidden_urlopen)
    generator = OllamaAnswerGenerator(
        max_output_tokens=6,
        daily_output_token_budget=5,
        budget=budget,
    )

    with pytest.raises(GenerationBudgetExceeded, match="would be exceeded"):
        generator.generate("Q", [])

    assert called is False
