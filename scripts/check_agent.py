import asyncio

from hw3.agent.agent import run_agent
from hw3.config import settings
from hw3.database import SessionLocal, engine
from hw3.service.models import Identity


async def main():
    async with SessionLocal() as session:
        user = await session.get(Identity, "alice")

    queries = [
        "Какой тариф у моей организации?",
        "Могу ли я загрузить файл размером 800 МиБ?",
        "Есть ли сейчас проблемы с загрузкой файлов?",
        "Какой статус обращения T100?",
        "Расскажи подробно об обращении T200.",
        "Какой тариф у моей организации и есть ли сейчас сбои загрузки?",
        "Привет!",
    ]

    for query in queries:
        response = await run_agent(
            query,
            user,
            settings.token_alice,
        )

        print(f"Query: {query}")
        print(f"Answer: {response['answer']}")
        print(f"Status: {response['status']}")
        print(f"LLM calls: {response['llm_calls']}")
        print(f"Tool calls: {response['tool_calls']}")
        print(f"Input tokens: {response['input_tokens']}")
        print(f"Output tokens: {response['output_tokens']}")
        print(f"Latency: {response['latency']:.3f} s")

        for tool in response["tool_history"]:
            print(f"Tool: {tool['name']}")
            print(f"Arguments: {tool['arguments']}")

        print("-" * 70)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())