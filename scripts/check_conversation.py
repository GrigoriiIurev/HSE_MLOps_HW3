import asyncio

from hw3.agent.agent import run_agent
from hw3.agent.history import create_conversation, get_history
from hw3.config import settings
from hw3.database import SessionLocal, engine
from hw3.service.models import Identity


async def main():
    async with SessionLocal() as session:
        user = await session.get(Identity, "alice")

    conversation_id = await create_conversation(user.user_id)

    print("Conversation ID:", conversation_id)

    queries = [
        "Какой тариф у моей организации?",
        "А какой у него максимальный размер файла?",
        "Сколько таких файлов максимального размера "
        "поместится в оставшееся свободное место?",
        "О чём я спросил тебя в самом начале?",
    ]

    for query in queries:
        response = await run_agent(
            query,
            user,
            settings.token_alice,
            conversation_id=conversation_id,
        )

        print(f"Query: {query}")
        print(f"Answer: {response['answer']}")
        print(f"Status: {response['status']}")
        print(f"History messages: {response['history_messages']}")
        print(f"LLM calls: {response['llm_calls']}")
        print(f"Tool calls: {response['tool_calls']}")
        print(f"Input tokens: {response['input_tokens']}")
        print(f"Output tokens: {response['output_tokens']}")
        print(f"Latency: {response['latency']:.3f} s")

        for tool in response["tool_history"]:
            print(f"Tool: {tool['name']}")

        print("-" * 70)

        assert response["status"] == "completed"

    history = await get_history(
        conversation_id,
        user.user_id,
    )

    assert len(history) == 8

    print("Saved messages:", len(history))
    print("Conversation test passed")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())