from types import SimpleNamespace

import pytest

from hw3.agent.budget import (
    BudgetExceeded,
    RequestBudget,
    current_budget,
)
from hw3.agent.llm import record_usage
from hw3.agent.pricing import calculate_cost


def test_cache_hit_price():
    assert calculate_cost(
        1_000_000, 0, 0
    ) == pytest.approx(0.006)


def test_cache_miss_price():
    assert calculate_cost(
        0, 1_000_000, 0
    ) == pytest.approx(0.30)


def test_output_price():
    assert calculate_cost(
        0, 0, 1_000_000
    ) == pytest.approx(1.20)


def test_mixed_price():
    assert calculate_cost(
        500000,
        500000,
        100000,
    ) == pytest.approx(0.273)


def test_budget_cost():
    budget = RequestBudget()

    budget.add_usage(
        1000,
        200,
        cache_hit_tokens=500,
    )

    assert budget.cache_hit_tokens == 500
    assert budget.cache_miss_tokens == 500

    assert budget.cost_usd() == pytest.approx(
        calculate_cost(500, 500, 200)
    )


def test_cost_limit(monkeypatch):
    monkeypatch.setattr(
        "hw3.agent.budget.MAX_COST_USD",
        0.0001,
    )

    budget = RequestBudget()

    with pytest.raises(BudgetExceeded):
        budget.add_usage(1000, 100)


def test_provider_usage():
    budget = RequestBudget()
    context = current_budget.set(budget)

    try:
        record_usage(
            SimpleNamespace(
                prompt_tokens=1000,
                completion_tokens=200,
                prompt_cache_hit_tokens=600,
            )
        )

        assert budget.cache_hit_tokens == 600
        assert budget.cache_miss_tokens == 400
        assert budget.output_tokens == 200

    finally:
        current_budget.reset(context)