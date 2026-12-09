import pytest

from hw3.agent.experiment import (
    get_config,
    load_config,
)


def test_baseline():
    config = load_config("baseline")

    assert config.name == "baseline"
    assert config.rag_top_k == 5
    assert config.temperature == 0.0
    assert config.prompt_version == "v1"


def test_candidate():
    config = load_config("candidate")

    assert config.name == "candidate"
    assert config.rag_top_k == 3
    assert config.temperature == 0.0
    assert config.prompt_version == "v1"


def test_default_config(monkeypatch):
    monkeypatch.delenv(
        "AGENT_CONFIG",
        raising=False,
    )

    assert get_config().name == "baseline"


def test_switch_config(monkeypatch):
    monkeypatch.setenv(
        "AGENT_CONFIG",
        "candidate",
    )

    assert get_config().rag_top_k == 3


def test_invalid_config():
    with pytest.raises(ValueError):
        load_config("unknown")


def test_single_parameter_change():
    baseline = load_config("baseline")
    candidate = load_config("candidate")

    assert baseline.temperature == candidate.temperature
    assert baseline.prompt_version == candidate.prompt_version
    assert baseline.rag_top_k != candidate.rag_top_k