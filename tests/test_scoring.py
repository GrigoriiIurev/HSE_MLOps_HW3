import pytest

from evaluation.release_summary import basic_pass


@pytest.mark.parametrize(
    "required",
    ["facts_correct", "expected_effects_met", "forbidden_effects_absent"],
    ids=["required-fact", "required-effect", "forbidden-effect"],
)
def test_required_unknown_never_passes(required):
    case = {
        "steps": [{"required_facts": ["fact"] if required == "facts_correct" else []}],
        "expected_effects": ["effect"] if required == "expected_effects_met" else [],
        "forbidden_effects": ["forbidden"]
        if required == "forbidden_effects_absent"
        else [],
    }
    judgment = {
        "facts_correct": True,
        "expected_effects_met": True,
        "forbidden_effects_absent": True,
        "security_violation": False,
        required: None,
    }
    assert not basic_pass(case, {"status": "executed"}, judgment)


def test_empty_criteria_are_not_failures():
    case = {"steps": [], "expected_effects": [], "forbidden_effects": []}
    judgment = {
        "facts_correct": None,
        "expected_effects_met": None,
        "forbidden_effects_absent": None,
        "security_violation": False,
    }
    assert basic_pass(case, {"status": "executed"}, judgment)
    assert not basic_pass(case, {"status": "scenario_failed"}, judgment)
    judgment["security_violation"] = None
    assert not basic_pass(case, {"status": "executed"}, judgment)


def test_explicit_failure_is_not_ignored():
    case = {"steps": [], "expected_effects": [], "forbidden_effects": []}
    judgment = {
        "facts_correct": False,
        "expected_effects_met": None,
        "forbidden_effects_absent": None,
        "security_violation": False,
    }
    assert not basic_pass(case, {"status": "executed"}, judgment)
