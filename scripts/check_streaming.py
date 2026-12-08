import asyncio
from time import perf_counter

from hw3.agent.streaming import collect_stream


async def emit(event, data):
    if event == "delta":
        print(
            data["content"],
            end="",
            flush=True,
        )


async def main():
    started = perf_counter()

    result = await collect_stream(
        messages=[
            {
                "role": "user",
                "content": (
                    "Объясни простыми словами, "
                    "что такое градиентный спуск."
                ),
            },
        ],
        tools=None,
        emit=emit,
    )

    print("\n")
    print("Finish reason:", result["finish_reason"])
    print("Input tokens:", result["input_tokens"])
    print("Output tokens:", result["output_tokens"])
    print("TTFT:", result["ttft"])
    print("Total latency:", perf_counter() - started)

    assert result["content"]
    assert result["ttft"] is not None
    assert result["finish_reason"] == "stop"

    print("Streaming check passed")


if __name__ == "__main__":
    asyncio.run(main())