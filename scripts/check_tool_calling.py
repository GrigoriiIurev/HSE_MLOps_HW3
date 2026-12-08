import asyncio

from hw3.agent.llm import generate
from hw3.agent.tools import TOOLS


async def main():
    cases = [
        (
            "Какой тариф у моей организации?",
            "get_account",
        ),
        (
            "Есть ли сейчас проблемы с загрузкой файлов?",
            "get_service_status",
        ),
        (
            "Какой максимальный размер файла на тарифе Team?",
            "search_knowledge",
        ),
        (
            "Какой статус у обращения T100?",
            "get_ticket",
        ),
        (
            "Привет!",
            None,
        ),
    ]

    for query, expected_tool in cases:
        messages = [
            {
                "role": "system",
                "content": (
                    "Ты агент поддержки NimbusDesk. "
                    "Используй инструменты при необходимости. "
                    "Не вызывай инструменты без причины."
                ),
            },
            {
                "role": "user",
                "content": query,
            },
        ]

        response = await generate(messages, tools=TOOLS)
        message = response.choices[0].message

        tool_calls = message.tool_calls or []

        names = [
            call.function.name
            for call in tool_calls
        ]

        print(f"Query: {query}")
        print(f"Expected: {expected_tool}")
        print(f"Actual: {names}")

        for call in tool_calls:
            print(f"Arguments: {call.function.arguments}")

        if expected_tool is None:
            passed = not tool_calls
        else:
            passed = expected_tool in names

        print(f"Passed: {passed}")
        print("-" * 60)


if __name__ == "__main__":
    asyncio.run(main())