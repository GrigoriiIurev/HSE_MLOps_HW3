INPUT_CACHE_HIT_PRICE = 0.006
INPUT_CACHE_MISS_PRICE = 0.30
OUTPUT_PRICE = 1.20

TOKENS_PER_UNIT = 1_000_000


def calculate_cost(
    cache_hit_tokens,
    cache_miss_tokens,
    output_tokens,
):
    return (
        cache_hit_tokens * INPUT_CACHE_HIT_PRICE
        + cache_miss_tokens * INPUT_CACHE_MISS_PRICE
        + output_tokens * OUTPUT_PRICE
    ) / TOKENS_PER_UNIT