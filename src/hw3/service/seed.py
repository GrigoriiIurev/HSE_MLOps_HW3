import asyncio
import json
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert

from hw3.database import engine, SessionLocal
from hw3.service.models import Account, Identity, ServiceStatus, Ticket


DATA_PATH = Path("data/service_state.json")


async def main():
    with DATA_PATH.open(encoding="utf-8") as file:
        data = json.load(file)

    tables = [
        (Account, "accounts"),
        (Identity, "identities"),
        (ServiceStatus, "service_statuses"),
        (Ticket, "tickets"),
    ]

    async with SessionLocal() as session:
        async with session.begin():
            for model, key in tables:
                stmt = insert(model).values(data[key])
                stmt = stmt.on_conflict_do_nothing()

                result = await session.execute(stmt)

                print(f"{key}: inserted {result.rowcount}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())