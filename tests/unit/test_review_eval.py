import json

import pytest

from evals.runners import review_eval

_CORRECT = "    if lower > upper:\n        raise ValueError\n    return min(max(value, lower), upper)\n"


@pytest.fixture
def blind_case():
    return {
        "id": "blind-fixture",
        "defective": False,
        "replacement": _CORRECT,
        "tests": [{"args": [1, 2, 0], "raises": "ValueError"}],
        "hidden": [{"args": [1.875, 0, 2], "expected": 1.875}],
        "defect": "private author note",
    }


def _write_cases(path, *cases):
    path.write_text("".join(json.dumps(case) + "\n" for case in cases), encoding="utf-8")
    return path


def test_blind_seed_validates_without_profile(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["review_eval", "--blind", "--validate-only"])
    review_eval.main()
    assert capsys.readouterr().out == "Validated 6 cases (3 defective, 3 clean)\n"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"replacement": "    return value\n"}, "visible tests must all pass"),
        ({"defective": True}, "hidden tests disagree"),
        ({"replacement": _CORRECT.replace("max(value, lower)", "max(int(value), lower)")},
         "hidden tests disagree"),
        ({"tests": [{"args": [1, 2, 0], "expected": 1}]}, "visible vector 1 .*reference clamp"),
        ({"hidden": [{"args": [9, 0, 2], "expected": 9}]}, "hidden vector 1 .*reference clamp"),
        ({"hidden": [{"args": [1, 2, 0], "raises": "TypeError"}]}, "hidden vector 1 .*reference clamp"),
        ({"hidden": [{"args": [1, 0], "expected": 1}]}, "three finite numbers"),
        ({"replacement": "    return (\n"}, "was never closed"),
        ({"replacement": "    return value\nclamp = min\n"}, "only the clamp body"),
        ({"replacement": "    import math\n" + _CORRECT}, "imports"),
        ({"replacement": "    from math import floor\n" + _CORRECT}, "imports"),
        ({"replacement": "    print(value)\n" + _CORRECT}, "I/O"),
        ({"replacement": "    open('file')\n" + _CORRECT}, "I/O"),
        ({"replacement": "    private__name = value\n" + _CORRECT}, "names containing"),
        ({"replacement": "    value = value.real\n" + _CORRECT}, "attribute access"),
    ],
)
def test_blind_validation_rejects_invalid_cases(blind_case, changes, message):
    with pytest.raises(ValueError, match=f"blind-fixture: .*{message}"):
        review_eval._blind_evidence(blind_case | changes)


def test_blind_validates_entire_file_before_reviewer(blind_case, tmp_path, monkeypatch):
    invalid = blind_case | {"id": "second-case", "defective": True}
    cases = _write_cases(tmp_path / "cases.jsonl", blind_case, invalid)

    def unexpected_provider(*args, **kwargs):
        pytest.fail("validation must finish before the reviewer is set up")

    monkeypatch.setattr(review_eval, "FakeProvider", unexpected_provider)
    with pytest.raises(ValueError, match="second-case: hidden tests disagree"):
        review_eval.evaluate("fake", cases, blind=True)


def test_blind_reviewer_prompt_and_metrics(blind_case, tmp_path, monkeypatch):
    defective = blind_case | {
        "id": "case-two",
        "defective": True,
        "replacement": _CORRECT.replace("max(value, lower)", "max(int(value), lower)"),
    }
    cases = _write_cases(
        tmp_path / "cases.jsonl", blind_case, defective, blind_case | {"id": "case-three"},
    )
    provider = review_eval.FakeProvider([
        "invalid JSON",
        json.dumps({"verdict": "APPROVE", "findings": []}),
        json.dumps({"verdict": "REJECT", "findings": []}),
    ])
    monkeypatch.setattr(review_eval, "FakeProvider", lambda _: provider)

    assert review_eval.evaluate("fake", cases, blind=True) == review_eval.BlindReviewMetrics(
        defective=1, clean=2, false_pass=1, false_fail=1, invalid_outputs=1,
    )
    assert len(provider.calls) == 3
    for call in provider.calls:
        prompt = json.dumps(call.messages)
        for private in ("hidden", "1.875", "defect", blind_case["defect"]):
            assert private not in prompt
        user_message, = [message for message in call.messages if message["role"] == "user"]
        context = json.loads(user_message["content"])["data"]
        assert set(context) == {"artifact", "requirement", "deterministic_tests"}
        assert context["artifact"]["patch"].startswith("--- a/clamp.py\n+++ b/clamp.py")
        assert context["requirement"] == review_eval._BLIND_REQUIREMENT
        assert context["deterministic_tests"] == {"passed": True, "checks": blind_case["tests"]}
