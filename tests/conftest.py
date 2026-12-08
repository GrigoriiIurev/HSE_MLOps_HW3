import pytest_asyncio

from hw3.database import engine


@pytest_asyncio.fixture(autouse=True)
async def dispose_engine():
    yield
    await engine.dispose()