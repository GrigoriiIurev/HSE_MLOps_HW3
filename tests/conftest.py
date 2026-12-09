import pytest
import pytest_asyncio


@pytest.fixture(autouse=True)
def no_paid_llm(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Real LLM calls are forbidden in ordinary tests")

    monkeypatch.setattr("hw3.agent.llm.get_llm_client", blocked)
    monkeypatch.setattr("hw3.agent.llm.AsyncOpenAI", blocked)


from hw3.database import engine


def pytest_make_parametrize_id(config, val, argname):
    from hw3.config import settings

    credentials = [
        settings.token_alice,
        settings.token_anton,
        settings.token_olga,
        settings.token_boris,
        settings.service_internal_key.get_secret_value(),
    ]
    if isinstance(val, str) and val in credentials:
        return "credential-" + argname
    return None


@pytest_asyncio.fixture(autouse=True)
async def dispose_engine():
    yield
    await engine.dispose()
