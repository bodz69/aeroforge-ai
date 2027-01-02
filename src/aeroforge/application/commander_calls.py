"""Journal commander calls, repairs, independent answers and the shared hover clock."""

import json
from collections.abc import Callable
from dataclasses import asdict, replace
from time import monotonic
from typing import Literal, cast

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
from aeroforge.skills import geofence, preflight, sheet_arithmetic
from aeroforge.skills.base import CheckedRole, RepairRules, Skill, ask_with_repair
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
            offset = 2 if "repair" in self.stage else 1
            request = replace(request, trace=replace(request.trace, attempt=request.trace.attempt + offset))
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
        ("skills", "base feedback geofence geometry preflight registry sheet_arithmetic telemetry"),
    ):
        sources.extend(package / folder / f"{name}.py" for name in names.split())
    pins = {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sources}
    for name in TASKS:
        profile, role = _role(name)
        schema = MODEL_CONTRACTS / f"{role.output_schema}.json"
        pins[name] = digest(encode([profile, asdict(role), digest(schema.read_bytes())]))
    return digest(encode(pins))


def sheet_issues(name: str, answer: Row, row: Row) -> list[str]:
    public = row["input"]
    if name == "reroute":
        if answer["command"] == "REROUTE" and not rules.reroute_violations(answer, row):
            return []  # A valid replacement route stands, whatever the sheet says.
        public = rules.rounded(public)
    return sheet_arithmetic.issues(name, answer, public)


def _independent(name: str, first: Row, row: Row) -> bool:
    """Preserve the independent second look for a well-formed refusal."""
    if rules.protected_stop(first):
        return False
    if name == "preflight":
        return (first["decision"] == "NO_GO" and not preflight.violations(first, row)
                and rules.computed_stop(name, first, row["input"]))
    if name == "geofence" and not first["feasible"] and not geofence.violations(first, row):
        sheet = first.get("sheet", {})
        # A target refusal must not turn into a shifted visit.
        public = row["input"]
        if rules.target_error(public["target"], public["zones"]):
            return False
        if not sheet.get("decision") and not any(sheet.values()):
            return True  # Legacy independent draw without a worksheet.
        return rules.computed_stop(name, first, public)
    return False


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
    check = task.violations
    assert check is not None

    def feedback(answer: Row, request: Row) -> list[str]:
        violations = check(answer, request)
        # Only a stop is reconsidered over its sums. An answer that permits flying and breaks no rule stands:
        # admission and the rule veto check it anyway, and repairing right answers turned six of them wrong (763310).
        # Plan refusals already include sheet errors in the final check.
        if name not in ("preflight", "geofence", "commander", "reroute") or not rules.stopped(answer):
            return violations
        return (violations + sheet_issues(name, answer, request))[:3]

    def policy(answer: Row) -> Literal["defer", "keep", "reconsider"]:
        if name == "plan" and rules.stopped(answer):
            return "reconsider" if rules.reconsider_plan(answer, row) else "keep"
        if allow_second and not journal.second and _independent(name, answer, row):
            return "defer"
        if rules.stopped(answer) and not (
            rules.computed_stop(name, answer, inputs)
            and (name not in ("preflight", "geofence") or journal.second)
            and (name == "reroute" or sheet_issues(name, answer, row))
        ):
            return "keep"
        return "reconsider"

    def draw(*, repair: bool = True) -> tuple[Row, list[str], Row]:
        return ask_with_repair(journal, role, replace(task, violations=feedback), row, profile, run_id + ":" + name,
                               enabled=repair, fresh_repair=True, repair_policy=policy)

    try:
        first, issues, final = draw()
        proposal = first
        if allow_second and _independent(name, first, row):
            journal.second = True
            proposal, stage["second_violations"], final = draw()
        elif (allow_second and name == "plan" and "answer" in stage.get("repair", {})
              and rules.stopped(final) and rules.reconsider_plan(final, row) and policy(first) != "keep"):
            # The original draw has spent the repair. Give the same goal one independent attempt.
            stage.update(violations=issues, repair_violations=check(final, row))
            journal.second = True
            proposal, stage["second_violations"], final = draw(repair=False)
    except ERRORS:
        stage.update(final=None, accepted=None, error="model_error")
    else:
        remaining = check(final, row)
        slips = sheet_issues(name, final, row)
        if name == "commander" and first["kind"] == "REFUSE" and final["kind"] == "SHAPE":
            # A repeated bad corner cannot disappear merely by unmarking the broken limit.
            slips = sheet_issues(name, dict(final, kind="REFUSE"), row)
        if slips:
            stage["final_sheet_issues"] = slips
        if journal.second and name == "plan":
            # Neither previous answer was valid. Only the independent answer can stand.
            remaining = stage["second_violations"]
        elif rules.stopped(first) and not rules.stopped(final):
            # A repaired refusal requires a clean sheet as well as all normal checks. An independent
            # second answer that permits the flight by itself needs the normal checks only.
            forbidden = rules.stopped(proposal) and policy(proposal) != "reconsider"
            if name == "commander" and final["kind"] != "SHAPE":
                forbidden = True
            if forbidden or remaining or slips and rules.stopped(proposal):
                if check(first, row):
                    remaining.append("A refusal cannot become permission to fly on repair.")
                else:
                    stage["rejected_change"] = remaining + slips or ["Refusal must stand."]
                    final, remaining = first, []
        elif journal.second and remaining:
            # An invalid second answer cannot displace a well-formed first refusal.
            stage["rejected_change"] = remaining
            final, remaining = first, []
        if name == "reroute" and stage["model_s"] >= 180:
            remaining.append("Hover deadline expired.")
        stage.update(violations=issues, final_violations=remaining, final=final, accepted=None if remaining else final)
        if remaining:
            stage["error"] = "rule_failure"
    save()
    return cast(Row | None, stage["accepted"])
