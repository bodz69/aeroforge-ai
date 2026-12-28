"""Exactly one MU6 repair, with a durable per-attempt journal and a shared hover clock."""

import json
from collections.abc import Callable
from dataclasses import asdict, replace
from time import monotonic
from typing import cast

from aeroforge.application import commander_rules as rules
from aeroforge.application.core_admission import Row
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.role_profiles import load_named_role
from aeroforge.domain.core_release import digest
from aeroforge.domain.model import (
    BudgetExceeded, InvalidStructuredOutput, ModelRequest, ModelResponse, ModelTimeout, ModelUsage, ProviderError,
)
from aeroforge.domain.uav import canonical_contract_json as encode
from aeroforge.skills import geofence, preflight
from aeroforge.skills.base import CheckedRole, RepairRules, Skill, ask_with_repair
from aeroforge.skills.registry import V3_PROFILE, V4_SKILLS, default_format, get, profile_for, role_for

PRECISE = V3_PROFILE
ERRORS = (BudgetExceeded, InvalidStructuredOutput, ModelTimeout, ProviderError)


def _reroute(row: Row) -> str:
    public = row["input"]
    return json.dumps(rules.rounded({k: public[k] for k in ("north_m", "east_m", "waypoints", "zones")}))


def _data(row: Row) -> str:
    return json.dumps(row["input"], ensure_ascii=False, separators=(",", ":"))


def _plan(row: Row) -> str:
    """Keep the settings for validation, but give plan its usual goal-only message."""
    goal = row["goal"]
    missing = rules.defaults(goal)
    if missing:
        vi = rules.language(goal) == "vi"
        parts = []
        if "takeoff_alt_m" in missing:
            altitude = missing["takeoff_alt_m"]
            parts.append(f"ở độ cao {altitude} m" if vi else f"at {altitude} m altitude")
        if "cruise_speed_mps" in missing:
            speed = missing["cruise_speed_mps"]
            parts.append(f"tốc độ {speed} m/s" if vi else f"at {speed} m/s")
        if vi:
            sentence = ("Bay " if "takeoff_alt_m" in missing else "Bay với ") + ", ".join(parts)
        else:
            sentence = "Fly " + " ".join(parts)
        goal = goal.rstrip()
        goal += (" " if goal.endswith((".", "?", "!")) else ". ") + sentence + "."
    return json.dumps({"goal": goal}, ensure_ascii=False)


TASKS: dict[str, Skill | RepairRules] = {
    "commander": RepairRules("commander", rules.commander_violations, _data),
    "plan": RepairRules("plan", rules.plan_violations, _plan),
    "geofence": geofence.SKILL,
    "preflight": preflight.SKILL,
    "reroute": RepairRules("reroute", rules.reroute_violations, _reroute),
    "flight_review": RepairRules("flight_review", rules.review_violations),
    "report": RepairRules("report", rules.report_violations, _data),
}


class _Journal:
    def __init__(self, gateway: Gateway, stage: Row, save: Callable[[], None], hover: bool,
                 checked: bool = False):
        self.keys = ("goal_check", "first", "repair") if checked else ("first", "repair")
        self.gateway, self.stage, self.save, self.hover = gateway, stage, save, hover

    def call(self, request: ModelRequest, *, repair_invalid: bool) -> ModelResponse:
        key = self.keys[request.trace.attempt - 1]
        fingerprint = digest(encode(asdict(request)))
        if key in self.stage:
            saved = self.stage[key]
            if saved["request_sha256"] != fingerprint:
                raise ValueError("Attempt inputs changed during resume")
            if "error" in saved:
                raise ProviderError(saved["error"])
            return ModelResponse(saved["content"], saved["answer"], [], ModelUsage(), 0, saved["revision"])
        if self.hover:
            remaining = 180 - self.stage["model_s"]
            if key == "repair" and remaining < 60:
                self.stage["repair_skipped"] = "under 60 seconds remaining"
                raise ModelTimeout("No repair window")
            request = replace(request, budget=replace(request.budget, deadline_s=remaining))
        attempt: Row = dict(request_sha256=fingerprint, deadline_s=request.budget.deadline_s)
        start = monotonic()
        try:
            response = self.gateway.call(request, repair_invalid=False)
        except ERRORS as exc:
            attempt["error"] = f"{type(exc).__name__}: {exc}"
            self._record(key, attempt, monotonic() - start)
            raise
        elapsed = monotonic() - start
        attempt.update(answer=response.parsed, content=response.content, revision=response.model_revision,
                       usage=asdict(response.usage))
        self._record(key, attempt, elapsed)
        return response

    def _record(self, key: str, attempt: Row, elapsed: float) -> None:
        attempt["seconds"] = elapsed
        self.stage[key] = attempt
        self.stage["model_s"] += elapsed
        self.save()


def ask_stage(
    gateway: Gateway, stages: Row, save: Callable[[], None], run_id: str, name: str,
    inputs: Row, goal: str = "",
) -> Row | None:
    task = get(name) if name in V4_SKILLS else TASKS[name]
    if name in V4_SKILLS or name in ("plan", "geofence", "preflight"):
        fmt = default_format(name)
        profile = profile_for(fmt, "coder_primary", name)
        role = role_for(name, answer_format=fmt)
    else:
        profile = PRECISE
        role = load_named_role("uav_" + name)
    # Checkpoints sort JSON keys. Keep generated request bytes identical after reload.
    row = json.loads(encode(dict(goal=goal, input=inputs)))
    stage = stages.setdefault(name, dict(profile=profile, model_s=0.0, input_sha256=digest(encode(row)), request=row))
    if stage["input_sha256"] != digest(encode(row)) or stage["profile"] != profile:
        raise ValueError("Stage input or profile changed during resume")
    if "accepted" in stage:
        return cast(Row | None, stage["accepted"])
    journal = _Journal(gateway, stage, save, name == "reroute", isinstance(role, CheckedRole))
    try:
        first, issues, final = ask_with_repair(journal, role, task, row, profile, run_id + ":" + name)
    except ERRORS:
        stage.update(final=None, accepted=None, error="model_error")
    else:
        assert task.violations is not None
        remaining = task.violations(final, {"input": inputs})
        # Cleaning up a refusal cannot grant permission to launch.
        if (first.get("feasible") is False and final.get("feasible") is True
                or first.get("decision") == "NO_GO" and final.get("decision") != "NO_GO"
                or first.get("kind") == "REFUSE" and final.get("kind") != "REFUSE"):
            remaining.append("A refusal cannot become permission to fly on repair.")
        if name == "reroute" and stage["model_s"] >= 180:
            remaining.append("Hover deadline expired.")
        stage.update(violations=issues, final_violations=remaining, final=final, accepted=None if remaining else final)
        if remaining:
            stage["error"] = "rule_failure"
    save()
    return cast(Row | None, stage["accepted"])
