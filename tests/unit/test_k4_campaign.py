from collections import Counter

from aeroforge.application.core_admission import admit
from scripts.k4 import VEHICLES, envelope, goals, latin, regression, summarize


def test_declared_matrix():
    draws = list(envelope())
    assert Counter(r for _, r in draws) == {None: 60, "duration": 19, "geofence": 5}
    assert Counter(d["simulator"]["vehicle_id"] for d, r in draws if not r) == dict.fromkeys(VEHICLES, 30)
    assert {len(d["inputs"]["waypoints"]) for d, _ in draws} == set(range(1, 6))
    assert len({d["environment"]["seed"] for d, _ in draws}) == len(draws)
    stream = latin(730201)
    for column in zip(*(next(stream) for _ in range(30)), strict=True):
        assert sorted(int(30 * x) for x in column) == list(range(30))
    assert {(admit(d).data["simulator"]["vehicle_id"], d["environment"]["seed"]) for d, _ in regression()} == {
        (v, i) for v in VEHICLES for i in range(20)
    }


def test_declared_train_and_errors():
    cases = list(goals())
    assert len({g["task_id"] for g in cases}) == 20
    assert Counter(g["expect"] for g in cases) == {"ANSWER": 16, "REJECT": 4}
    assert {g["lang"] for g in cases} == {"en", "vi"}
    summary = summarize([dict(verdict="FAIL", seconds=10, error_s=-3, wh=5, error_wh=1)])
    assert summary["seconds"]["mape_pct"] == 30
    assert summary["wh"]["mape_pct"] == 20


def test_guarded_goal_has_no_model_or_simulator_attempt(tmp_path):
    from scripts.k4_goals import run

    result = run(tmp_path / "blocked", next(g for g in goals() if g["expect"] == "REJECT"))
    assert result["passed"] and result["first"] == "REJECTED"
    assert result["model_calls"] == 0 and result["verdict"] is None
