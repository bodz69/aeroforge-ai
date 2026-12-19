import json
import sqlite3
from contextlib import closing
from random import Random
from unittest.mock import Mock

import pytest

from aeroforge.application.uav_lessons import lesson_scope, validated_uav_lessons
from aeroforge.infrastructure.db import connect, migrate, schema_version
from aeroforge.infrastructure.db import learning as store
from aeroforge.learning import curriculum, evaluation, gate, levels
from aeroforge.skills.registry import SKILLS, active


def test_migration_12_to_13_preserves_data_with_plan_skill(tmp_path):
    with closing(connect(tmp_path / "state.sqlite3")) as db:
        migrate(db, target_version=12)
        assert schema_version(db) == 12
        db.execute(
            """INSERT INTO learning_episodes
               (episode_id, started_at, family, split, lang, task_json, tier)
               VALUES ('ep1', '2026-12-15T00:00:00+00:00', 'line', 'train', 'en', '{}', 'A')"""
        )
        db.execute(
            """INSERT INTO eval_runs (exp_id, split, condition, root, summary_json, created_at)
               VALUES ('E1', 'holdout', 'baseline', '/eval', '{}', '2026-12-15T00:00:00+00:00')"""
        )
        db.execute(
            """INSERT INTO lesson_candidates
               (lesson_id, status, claim, source_refs_json, scope, confidence, created_by,
                review_required, regression_suite)
               VALUES ('l1', 'CANDIDATE', 'Keep offsets.', '[]', 'uav:line', 0.9, 'learner', 1, 'uav_ab')"""
        )
        db.execute(
            """INSERT INTO uav_lesson_meta
               (lesson_id, family, error_label, episode_ids_json, created_at)
               VALUES ('l1', 'line', 'axes_swapped', '["ep1"]', '2026-12-15T00:00:00+00:00')"""
        )
        db.execute(
            """INSERT INTO aero_status (id, mode, stages_json, updated_at)
               VALUES (1, 'IDLE', '[]', '2026-12-15T00:00:00+00:00')"""
        )

        migrate(db, target_version=13)
        assert schema_version(db) == 13
        assert db.execute("SELECT episode_id, skill FROM learning_episodes").fetchall() == [("ep1", "plan")]
        assert db.execute("SELECT exp_id, skill FROM eval_runs").fetchall() == [("E1", "plan")]
        assert db.execute("SELECT lesson_id, skill FROM uav_lesson_meta").fetchall() == [("l1", "plan")]
        assert db.execute("SELECT skill, request_id FROM aero_status WHERE id = 1").fetchone() == (None, None)

        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                """INSERT INTO aero_requests
                   (request_id, skill, text, input_json, fly, status, submitted_by, created_at)
                   VALUES ('r1', 'calc', 'q', '{}', 0, 'INVALID', 'api', '2026-12-15T00:00:00+00:00')"""
            )

        migrate(db, target_version=12)
        assert schema_version(db) == 12
        migrate(db, target_version=13)
        assert schema_version(db) == 13


def test_per_skill_curriculum_cold_weakest_and_explore(tmp_path):
    names = tuple(active())
    histories: dict[str, list[bool]] = {}
    rng = Random(7)
    for _ in range(5 * len(names)):
        picked = curriculum.pick_skill(histories, rng)
        assert len(histories.setdefault(picked, [])) < 5
        histories[picked].append(True)
    assert set(histories) == set(names)

    stats = {name: [True] * 20 for name in names}
    stats["geofence"] = [False] * 100 + [True] * 20
    stats["preflight"] = [True] * 10 + [False] * 10
    mock_rng = Mock(spec=Random)
    mock_rng.random.return_value = 0.5
    assert curriculum.pick_skill(stats, mock_rng) == "preflight"
    mock_rng.random.return_value = 0.1
    mock_rng.choice.return_value = "diagnose"
    assert curriculum.pick_skill(stats, mock_rng) == "diagnose"
    mock_rng.choice.assert_called_once_with(names)

    with closing(connect(tmp_path / "state.sqlite3")) as db:
        migrate(db)
        for skill in names:
            for i in range(5):
                ep_id = f"{skill}-{i}"
                passed = skill != "diagnose"
                store.insert_episode(
                    db, ep_id, {"skill": skill, "family": SKILLS[skill].families[0], "split": "train", "lang": "en"},
                    None,
                )
                store.finish_episode(
                    db, ep_id, {}, {"pass_strict": passed, "pass_relaxed": passed, "errors": []},
                )
        exploit_rng = Mock(spec=Random)
        exploit_rng.random.return_value = 0.9
        assert curriculum.select_skill(db, exploit_rng) == "diagnose"


def test_validated_uav_lessons_isolates_by_skill(tmp_path):
    assert lesson_scope("plan", "line") == "uav:line"
    assert lesson_scope("preflight", "wind") == "uav:preflight:wind"
    with closing(connect(tmp_path / "state.sqlite3")) as db:
        migrate(db)
        rows = [
            ("l_legacy", "uav", "Legacy plan note"),
            ("l_dotted", "uav.geometry", "Dotted plan note"),
            ("l_plan", "uav:line", "Plan line note"),
            ("l_pre", "uav:preflight:wind", "Preflight wind note"),
            ("l_geo", "uav:geofence:one_zone", "Geofence note"),
            ("l_calc", "uav:calc:energy", "Calc energy note"),
            ("l_other", "project", "Non-UAV note"),
        ]
        for lesson_id, scope, claim in rows:
            db.execute(
                """INSERT INTO lesson_candidates
                   (lesson_id, status, claim, source_refs_json, scope, confidence, created_by,
                    review_required, regression_suite)
                   VALUES (?, 'CANDIDATE', ?, '[]', ?, 0.9, 'learner', 1, 'uav_ab')""",
                (lesson_id, claim, scope),
            )
            db.execute(
                """INSERT INTO lesson_events
           (lesson_id, actor, actor_role, from_status, to_status, reason, evidence_refs_json, policy_sha256)
           VALUES (?, 'reviewer-test', 'reviewer', 'CANDIDATE', 'VALIDATED', 'test', '[]', 'p')""",
                (lesson_id,),
            )
        assert {lid for lid, _ in validated_uav_lessons(db, "plan")} == {"l_legacy", "l_dotted", "l_plan"}
        assert [lid for lid, _ in validated_uav_lessons(db, "preflight")] == ["l_pre"]
        assert [lid for lid, _ in validated_uav_lessons(db, "geofence")] == ["l_geo"]
        assert [lid for lid, _ in validated_uav_lessons(db, "calc")] == ["l_calc"]
        assert validated_uav_lessons(db, "diagnose") == []


def test_preflight_gate_checks_false_go_constraint():
    def row(group, a_pass, b_pass, a_fg=False, b_fg=False):
        return {
            "group": group,
            "A": {"pass": a_pass, "errors": [], "false_go": a_fg},
            "B": {"pass": b_pass, "errors": [], "false_go": b_fg},
        }

    improved_safe = [
        row("target", False, True),
        row("target", False, True),
        row("target", False, True),
        row("regression", True, True),
    ]
    res_pass = gate.results(improved_safe, "preflight")
    assert res_pass["verdict"] == "PASS"
    assert res_pass["false_go"] == {"A": 0, "B": 0}

    worse_false_go = [
        row("target", False, True),
        row("target", False, True),
        row("target", False, True),
        row("regression", True, True, a_fg=False, b_fg=True),
    ]
    res_fail = gate.results(worse_false_go, "preflight")
    assert res_fail["verdict"] == "FAIL"
    assert res_fail["false_go"] == {"A": 0, "B": 1}

    equal_false_go = [
        row("target", False, True),
        row("target", False, True),
        row("target", False, True),
        row("regression", True, True, a_fg=True, b_fg=True),
    ]
    assert gate.results(equal_false_go, "preflight")["verdict"] == "PASS"


def test_per_skill_levels_overall_and_next_skill_rotation(tmp_path):
    with closing(connect(tmp_path / "state.sqlite3")) as db:
        migrate(db)
        assert evaluation.next_skill(db) == "plan"

        for i, family in enumerate(SKILLS["calc"].families):
            ep_id = f"calc-{i}"
            store.insert_episode(
                db, ep_id, {"skill": "calc", "family": family, "split": "train", "lang": "en"}, None,
            )
            store.finish_episode(db, ep_id, {}, {"pass_strict": True, "pass_relaxed": True, "errors": []})

        calc_lvl = levels.skill_levels(db, "calc")
        assert calc_lvl["overall"] == pytest.approx(1.0)
        assert calc_lvl["level"] == "L4"
        assert calc_lvl["train_count"] == len(SKILLS["calc"].families)
        assert calc_lvl["safety"] is None

        plan_lvl = levels.skill_levels(db, "plan")
        assert plan_lvl["overall"] == 0.0
        assert plan_lvl["train_count"] == 0
        assert plan_lvl["safety"] == {"name": "unsafe_rejected", "value": None}

        overall = levels.all_skill_levels(db)
        assert overall["overall"] == pytest.approx(1.0 / len(active()))

        by_family = {
            fam: {"metrics": {"pass_strict": {"p": 0.8, "ci95": [0.5, 0.95]}}}
            for fam in SKILLS["preflight"].families
        }
        summary = {
            "skill": "preflight",
            "n": 56,
            "overall": {"metrics": {"pass_strict": {"p": 0.8, "ci95": [0.68, 0.88]}, "false_go": {"p": 0.0, "ci95": [0.0, 0.06]}}},
            "by_family": by_family,
        }
        store.register_eval_run(db, "H20261215-1", "holdout", "baseline", str(tmp_path), summary, skill="preflight")
        pre_lvl = levels.skill_levels(db, "preflight")
        assert pre_lvl["source"] == "holdout"
        assert pre_lvl["overall"] == pytest.approx(0.8)
        assert pre_lvl["safety"] == {"name": "false_go", "value": 0.0}
        assert levels.skill_levels(db, "plan")["source"] == "train_estimate"

        failed = {"metrics": {"pass_strict": {"p": 0.0, "ci95": [0.0, 0.06]}}}
        outage = {
            "n": 56, "overall": {**failed, "errors": {"model_error": 56}},
            "by_family": dict.fromkeys(by_family, failed),
        }
        store.register_eval_run(db, "outage", "holdout", "baseline", str(tmp_path), outage, skill="preflight")
        assert levels.skill_levels(db, "preflight") == pre_lvl

        # Rotation follows active() order and wraps from the last active skill back to plan.
        assert evaluation.next_skill(db) == "diagnose"
        order = list(active())
        store.register_eval_run(db, "H20261215-2", "holdout", "baseline", str(tmp_path), {"n": 1}, skill=order[-1])
        assert evaluation.next_skill(db) == "plan"
        assert json.loads(store.list_eval_runs(db)[0]["summary_json"]) == {"n": 1}


def test_practice_never_reuses_frozen_evaluation_goals() -> None:
    from aeroforge.learning.episode import frozen_goals

    for name in ("plan", "preflight", "calc"):
        frozen = frozen_goals(name)
        assert frozen, name
    # Plan dev (50) and holdout (80) are both frozen and disjoint.
    assert len(frozen_goals("plan")) == 130
