"""Journal commander calls, one repair or independent preflight, and the shared hover clock."""

import json
from collections.abc import Callable
from dataclasses import asdict, replace
from time import monotonic
from typing import cast

from aeroforge.application import commander_rules as rules
from aeroforge.application.core_admission import Row
from aeroforge.application.model_gateway import Gateway, SeededRequest
from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.application.role_profiles import RoleProfile, load_named_role
from aeroforge.domain.core_release import ROOT, digest
from aeroforge.domain.model import (
    BudgetExceeded, InvalidStructuredOutput, ModelRequest, ModelResponse, ModelTimeout, ModelUsage, ProviderError,
)
from aeroforge.domain.uav import canonical_contract_json as encode
from aeroforge.skills import geofence, preflight
from aeroforge.skills.base import CheckedRole, RepairRules, Skill, ask, ask_with_repair
from aeroforge.skills.registry import V3_PROFILE, V4_SKILLS, default_format, get, profile_for, role_for

PRECISE = V3_PROFILE
ERRORS = (BudgetExceeded, InvalidStructuredOutput, ModelTimeout, ProviderError)


def _reroute(row: Row) -> str:
    public = row["input"]
    view = rules.rounded({k: public[k] for k in ("north_m", "east_m", "waypoints", "zones")})
    view["zones"][-1]["new"] = True
    return json.dumps(view)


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
        self.second = False

    def call(self, request: ModelRequest, *, repair_invalid: bool) -> ModelResponse:
        key = self.keys[request.trace.attempt - 1]
        if self.second:
            key = "second" if request.trace.attempt == 1 else "second_repair"
            request = replace(request, trace=replace(request.trace, attempt=request.trace.attempt + 1))
        if request.trace.task_id.endswith(":preflight") or self.second:
            # Same public input, independent deterministic draws. No simulator seed enters sampling.
            seed = int(self.stage["input_sha256"][:7], 16) + request.trace.attempt
            request = SeededRequest(request.model_profile, request.messages, request.response_schema,
                                    request.tools, request.budget, request.trace, seed)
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
        if isinstance(request, SeededRequest):
            attempt["seed"] = request.seed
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


def _role(name: str) -> tuple[str, RoleProfile]:
    if name == "plan":
        return PRECISE, load_named_role("uav_commander_plan")
    if name in V4_SKILLS or name in ("plan", "geofence", "preflight"):
        fmt = default_format(name)
        return profile_for(fmt, "coder_primary", name), role_for(name, answer_format=fmt)
    return PRECISE, load_named_role("uav_" + name)


def pipeline_sha256() -> str:
    """Pin the ground software and model contracts independently of the flight core."""
    package = ROOT / "src/aeroforge"
    sources = [ROOT / "scripts/commander.py", package / "research/grader.py",
               package / "infrastructure/model_gateway/ollama.py", package / "infrastructure/core_executor.py"]
    for folder, names in (
        ("application", "commander commander_calls commander_rules uav_goal_guard model_gateway model_registry role_profiles"),
        ("skills", "base feedback geofence geometry preflight registry telemetry"),
    ):
        sources.extend(package / folder / f"{name}.py" for name in names.split())
    pins = {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sources}
    for name in TASKS:
        profile, role = _role(name)
        schema = MODEL_CONTRACTS / f"{role.output_schema}.json"
        pins[name] = digest(encode([profile, asdict(role), digest(schema.read_bytes())]))
    return digest(encode(pins))


def ask_stage(
    gateway: Gateway, stages: Row, save: Callable[[], None], run_id: str, name: str,
    inputs: Row, goal: str = "", *, allow_second: bool = False,
) -> Row | None:
    task = get(name) if name in V4_SKILLS else TASKS[name]
    profile, role = _role(name)
    # Checkpoints sort JSON keys. Keep generated request bytes identical after reload.
    row = json.loads(encode(dict(goal=goal, input=inputs)))
    stage = stages.setdefault(name, dict(profile=profile, model_s=0.0, input_sha256=digest(encode(row)), request=row))
    if stage["input_sha256"] != digest(encode(row)) or stage["profile"] != profile:
        raise ValueError("Stage input or profile changed during resume")
    if "accepted" in stage:
        return cast(Row | None, stage["accepted"])
    journal = _Journal(gateway, stage, save, name == "reroute", isinstance(role, CheckedRole))
    try:
        trace = run_id + ":" + name
        first, issues, final = ask_with_repair(journal, role, task, row, profile, trace, fresh_repair=True)
        if name == "preflight" and allow_second and not issues and first["decision"] == "NO_GO":
            journal.second = True
            final = ask(journal, role, task.user_message(row), profile, trace)
        if name == "geofence" and allow_second and final.get("feasible") is False:
            # "No route" may be a slip in the sums. A route found now still has to pass every later check.
            journal.second = True
            assert task.violations is not None
            found, _, again = ask_with_repair(journal, role, task, row, profile, trace, fresh_repair=True)
            if found["feasible"] and not task.violations(again, row):  # otherwise the refusal stands
                final = again
    except ERRORS:
        stage.update(final=None, accepted=None, error="model_error")
    else:
        assert task.violations is not None
        remaining = task.violations(final, row)
        # Cleaning up a refusal cannot grant permission to launch.
        if (not journal.second and first.get("feasible") is False and final.get("feasible") is True
                or not journal.second and first.get("decision") == "NO_GO" and final.get("decision") != "NO_GO"
                or first.get("kind") == "REFUSE" and final.get("kind") != "REFUSE"):
            remaining.append("A refusal cannot become permission to fly on repair.")
        if name == "reroute" and stage["model_s"] >= 180:
            remaining.append("Hover deadline expired.")
        stage.update(violations=issues, final_violations=remaining, final=final, accepted=None if remaining else final)
        if remaining:
            stage["error"] = "rule_failure"
    save()
    return cast(Row | None, stage["accepted"])
