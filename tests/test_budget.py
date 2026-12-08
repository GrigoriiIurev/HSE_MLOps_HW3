import pytest

from hw3.agent.budget import (
    BudgetExceeded,
    RequestBudget,
    MAX_INPUT_TOKENS,
    MAX_OUTPUT_TOKENS,
    MAX_PROVIDER_ATTEMPTS,
)


def test_usage():
    budget = RequestBudget()

    budget.add_usage(100, 50)
    budget.add_usage(200, 70)

    assert budget.input_tokens == 300
    assert budget.output_tokens == 120


def test_input_limit():
    budget = RequestBudget()

    with pytest.raises(BudgetExceeded):
        budget.add_usage(MAX_INPUT_TOKENS + 1, 0)


def test_output_limit():
    budget = RequestBudget()

    with pytest.raises(BudgetExceeded):
        budget.add_usage(0, MAX_OUTPUT_TOKENS + 1)


def test_remaining_tokens():
    budget = RequestBudget()

    budget.add_usage(100, 500)

    assert budget.remaining_output_tokens() == (
        MAX_OUTPUT_TOKENS - 500
    )


def test_exact_limit():
    budget = RequestBudget()

    budget.add_usage(
        MAX_INPUT_TOKENS,
        MAX_OUTPUT_TOKENS,
    )

    assert budget.remaining_output_tokens() == 0


def test_provider_attempts():
    budget = RequestBudget()

    for _ in range(MAX_PROVIDER_ATTEMPTS):
        budget.add_attempt()

    with pytest.raises(BudgetExceeded):
        budget.add_attempt()

    assert budget.provider_attempts == MAX_PROVIDER_ATTEMPTS