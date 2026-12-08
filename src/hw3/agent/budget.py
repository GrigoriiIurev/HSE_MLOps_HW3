import json
from contextvars import ContextVar
from dataclasses import dataclass

from hw3.agent.pricing import calculate_cost


MAX_INPUT_TOKENS = 30000
MAX_OUTPUT_TOKENS = 5120
MAX_CONCURRENT_REQUESTS = 8
MAX_PROVIDER_ATTEMPTS = 15
MAX_COST_USD = 0.02


class BudgetExceeded(Exception):
    pass


@dataclass
class RequestBudget:
    input_tokens: int = 0
    output_tokens: int = 0
    provider_attempts: int = 0
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0

    def add_usage(
        self,
        input_tokens,
        output_tokens,
        cache_hit_tokens=0,
    ):
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.cache_hit_tokens += cache_hit_tokens
        self.cache_miss_tokens += (
            input_tokens - cache_hit_tokens
        )

        self.check()

    def add_attempt(self):
        if self.provider_attempts >= MAX_PROVIDER_ATTEMPTS:
            raise BudgetExceeded("Provider attempt limit exceeded")

        self.provider_attempts += 1

    def cost_usd(self):
        return calculate_cost(
            self.cache_hit_tokens,
            self.cache_miss_tokens,
            self.output_tokens,
        )

    def check(self):
        if self.input_tokens > MAX_INPUT_TOKENS:
            raise BudgetExceeded("Input token budget exceeded")

        if self.output_tokens > MAX_OUTPUT_TOKENS:
            raise BudgetExceeded("Output token budget exceeded")

        if self.cost_usd() > MAX_COST_USD:
            raise BudgetExceeded("Cost budget exceeded")

    def remaining_output_tokens(self):
        return max(
            0,
            MAX_OUTPUT_TOKENS - self.output_tokens,
        )

    def remaining_input_tokens(self):
        return max(
            0,
            MAX_INPUT_TOKENS - self.input_tokens,
        )

    def check_before_call(self, messages, tools):
        estimated = estimate_input_tokens(
            messages,
            tools,
        )

        if estimated > self.remaining_input_tokens():
            raise BudgetExceeded("Input token budget exceeded")

        if self.remaining_output_tokens() == 0:
            raise BudgetExceeded("Output token budget exceeded")

        self.check()

    def summary(self):
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "provider_attempts": self.provider_attempts,
            "cache_hit_tokens": self.cache_hit_tokens,
            "cache_miss_tokens": self.cache_miss_tokens,
            "cost_usd": self.cost_usd(),
            "remaining_output_tokens": (
                self.remaining_output_tokens()
            ),
        }


def estimate_input_tokens(messages, tools=None):
    payload = json.dumps(
        {
            "messages": messages,
            "tools": tools,
        },
        ensure_ascii=False,
    )

    return len(payload.encode("utf-8"))


current_budget = ContextVar(
    "current_budget",
    default=None,
)