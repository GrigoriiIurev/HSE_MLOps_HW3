import asyncio

import pytest

from hw3.agent.budget import (
    BudgetExceeded,
    RequestBudget,
    current_budget,
    MAX_OUTPUT_TOKENS,
)
from hw3.agent.llm import generation_params


MESSAGES = [
    {
        "role": "user",
        "content": "Привет",
    }
]


def test_output_limit():
    budget = RequestBudget(
        output_tokens=MAX_OUTPUT_TOKENS - 100
    )

    context = current_budget.set(budget)

    try:
        params = generation_params(
            MESSAGES,
            None,
        )

        assert params["max_tokens"] == 100
        assert budget.provider_attempts == 1

    finally:
        current_budget.reset(context)


def test_exhausted_output_budget():
    budget = RequestBudget(
        output_tokens=MAX_OUTPUT_TOKENS
    )

    context = current_budget.set(budget)

    try:
        with pytest.raises(BudgetExceeded):
            generation_params(MESSAGES, None)

        assert budget.provider_attempts == 0

    finally:
        current_budget.reset(context)


def test_large_input():
    budget = RequestBudget()

    context = current_budget.set(budget)

    try:
        with pytest.raises(BudgetExceeded):
            generation_params(
                [
                    {
                        "role": "user",
                        "content": "a" * 40000,
                    }
                ],
                None,
            )

        assert budget.provider_attempts == 0

    finally:
        current_budget.reset(context)


@pytest.mark.asyncio
async def test_parallel_budgets():
    async def worker(tokens):
        budget = RequestBudget()
        context = current_budget.set(budget)

        try:
            await asyncio.sleep(0)

            current_budget.get().add_usage(
                tokens,
                10,
            )

            await asyncio.sleep(0)

            return current_budget.get().input_tokens

        finally:
            current_budget.reset(context)

    results = await asyncio.gather(
        worker(100),
        worker(200),
        worker(300),
    )

    assert results == [100, 200, 300]

    assert current_budget.get() is None