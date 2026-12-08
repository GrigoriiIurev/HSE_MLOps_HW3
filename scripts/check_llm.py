import asyncio
from time import perf_counter

from hw3.agent.llm import generate


async def main():
    messages = [
        {
            "role": "system",
            "content": "Ты ассистент технической поддержки. Отвечай кратко.",
        },
        {
            "role": "user",
            "content": "Что такое RAG? Ответь одним предложением.",
        },
    ]

    start = perf_counter()
    response = await generate(messages)
    elapsed = perf_counter() - start

    print("Model:", response.model)
    print("Answer:", response.choices[0].message.content)
    print("Input tokens:", response.usage.prompt_tokens)
    print("Output tokens:", response.usage.completion_tokens)
    print("Total tokens:", response.usage.total_tokens)
    print(f"Latency: {elapsed:.3f} s")


if __name__ == "__main__":
    asyncio.run(main())