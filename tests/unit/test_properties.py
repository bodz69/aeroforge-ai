import json
import math
import subprocess
import sys

import pytest

from aeroforge.verification.properties import booleans, check, floats, integers, raises, sampled_from, tuples


def test_seed_replays_draws_and_different_seeds_change_them():
    def draws(seed):
        seen = []
        result = check(
            lambda *args: seen.append(args), integers(-100, 100), floats(-10, 10),
            booleans(), sampled_from(("a", "b")), seed=seed, examples=50,
        )
        assert result.passed
        assert result.examples_run == 50
        return seen

    assert draws(13) == draws(13)
    assert draws(13) != draws(14)


def test_number_strategies_cover_edges_and_equal_values():
    limit = 2**60
    ints = integers(-limit, limit)
    seen = []
    result = check(lambda *args: seen.append(args), ints, ints, floats(-limit, limit), seed=9, examples=500)

    assert result.passed
    assert {-limit, limit, 0, 2**53 - 1, 2**53 + 1} <= {left for left, _, _ in seen}
    assert any(left == right for left, right, _ in seen)
    assert any(left < 0 < right for left, right, _ in seen)
    float_edges = (-float(limit), float(limit), 0.0, -0.0, -math.ulp(0.0), math.ulp(0.0))
    assert {value.hex() for value in float_edges} <= {value.hex() for _, _, value in seen}


def test_shrink_finds_minimum_for_threshold_bug():
    seen = []

    def prop(value):
        seen.append(value)
        return value < 17

    result = check(prop, integers(10, 100), seed=0)

    assert seen[0] > 17
    assert not result.passed
    assert result.counterexample == (17,)
    assert result.failure == "property returned False"
    assert check(prop, integers(10, 100), seed=0) == result


def test_tuples_shrink_each_mapped_and_filtered_element():
    evens = integers(0, 32).map(lambda value: value * 2)
    above_one = integers(0, 32).filter(lambda value: value >= 2)
    result = check(lambda pair: pair[0] < 6 or pair[1] < 3, tuples(evens, above_one), seed=4)

    assert result.counterexample == ((6, 3),)
    assert check(lambda value: value < 1.0, floats(0.0, 10.0), seed=4).counterexample == (1.0,)


def test_raises_accepts_a_subclass():
    class InvalidValue(ValueError):
        pass

    def prop(value):
        with raises(ValueError):
            raise InvalidValue(value)

    assert check(prop, booleans()).passed


@pytest.mark.parametrize(
    ("error", "message"),
    [(None, "AssertionError: expected ValueError"), (TypeError, "TypeError: wrong exception")],
)
def test_raises_reports_missing_or_wrong_exception(error, message):
    def prop(value):
        with raises(ValueError):
            if error is not None:
                raise error("wrong exception")

    result = check(prop, integers(0, 10))
    assert result.counterexample == (0,)
    assert result.failure == message


@pytest.mark.parametrize(("suite", "code", "counterexample"), [("PASSING", 0, None), ("FAILING", 1, [3])])
def test_cli_exit_codes_and_json(tmp_path, suite, code, counterexample):
    (tmp_path / "example_suite.py").write_text(
        "from aeroforge.verification.properties import Property, integers\n"
        "inputs = (integers(0, 10),)\n"
        "PASSING = [Property('nonnegative', lambda value: value >= 0, inputs)]\n"
        "FAILING = [Property('below_three', lambda value: value < 3, inputs)]\n",
        encoding="utf-8",
    )
    proc = subprocess.run(
        [sys.executable, "-m", "aeroforge.verification.properties", f"example_suite:{suite}",
         "--seed", "19", "--examples", "12"],
        cwd=tmp_path, capture_output=True, text=True, timeout=10,
    )

    assert proc.returncode == code, proc.stderr
    summary = json.loads(proc.stdout)
    assert (summary["seed"], summary["examples"], summary["passed"]) == (19, 12, code == 0)
    result, = summary["properties"]
    assert result["passed"] == summary["passed"]
    assert result["counterexample"] == counterexample
    assert 1 <= result["examples_run"] <= 12
