import asyncio
import json

from hw3.agent.tool_executor import execute_tool
from hw3.config import settings
from hw3.database import SessionLocal, engine
from hw3.service.models import Identity


async def main():
    async with SessionLocal() as session:
        user = await session.get(Identity, "alice")

    cases = [
        ("get_account", {}),
        ("get_service_status", {"service_id": "upload"}),
        ("get_ticket", {"ticket_id": "T100"}),
        ("get_ticket", {"ticket_id": "T200"}),
        ("get_account", {"tenant_id": "borealis"}),
        ("get_service_status", {"service_id": "unknown"}),
        ("unknown_tool", {}),
        (
            "search_knowledge",
            {"query": "Максимальный размер файла на Team"},
        ),
    ]

    for name, arguments in cases:
        result = await execute_tool(
            name,
            json.dumps(arguments),
            user,
            settings.token_alice,
        )

        print(f"Tool: {name}")
        print(f"Arguments: {arguments}")
        print(
            json.dumps(
                result,
                ensure_ascii=False,
                indent=2,
            )
        )
        print("-" * 60)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())