"""Preregister and resume UAV skill experiments with local model traces."""

import hashlib
import json
import subprocess
from collections.abc import Callable
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import MODEL_CONTRACTS, ModelRegistry
from aeroforge.application.role_profiles import RoleProfile
from aeroforge.application.uav_planning import PlanOutcome
from aeroforge.domain.model import BudgetExceeded, InvalidStructuredOutput, ModelTimeout, ProviderError
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.model_traces import SqliteModelTraces
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider
from aeroforge.research.grader import VERSION, grade
from aeroforge.research.taskbank import Row
from aeroforge.skills import plan
from aeroforge.skills.base import CheckedRole, Skill, ask, ask_with_repair
from aeroforge.skills.registry import (
    REASONS_FIRST, SHEET_SKILLS, AnswerFormat, check_pins, default_format, get, profile_for, role_for,
)

type StageCallback = Callable[[str, str, str | None], None]
type Planner = Callable[..., PlanOutcome]
type Key = tuple[str, int]


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _commit() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent, text=True, stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        # Deployments are exported with `git archive` plus a REVISION file at the app root.
        revision = Path(__file__).resolve().parents[3] / "REVISION"
        try:
            return revision.read_text(encoding="utf-8").strip() or None
        except OSError:
            return None


def _preregister(directory: Path, protocol: Row) -> None:
    path = directory / "prereg.json"
    if path.exists():
        existing = json.loads(path.read_bytes())
        # Reuse the original creation time across interruptions.
        created = existing.pop("created_at", None)
        if not created or existing != protocol:
            raise ValueError("Preregistration mismatch. Use a new experiment ID for a changed protocol.")
        return
    if (directory / "raw.jsonl").exists():
        raise ValueError("Cannot resume raw results without their preregistration")
    with path.open("x", encoding="utf-8") as output:
        json.dump({**protocol, "created_at": _now()}, output, indent=2)
        output.write("\n")


def read_rows(path: Path) -> dict[Key, Row]:
    rows = {}
    with path.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            key = row["task_id"], row["repeat"]
            if key in rows:
                raise ValueError(f"Duplicate observation {key} in {path}")
            rows[key] = row
    return rows


def _answer(
    skill: Skill, task: Row, gateway: Gateway, role: RoleProfile, profile: str, trace_id: str,
    notes: str | None, on_stage: StageCallback | None, system: bool,
) -> tuple[Row, Row]:
    current = "proposal"

    def active(stage: str) -> None:
        nonlocal current
        if on_stage:
            if current == "goal_check":
                on_stage(current, "done", None)
            if stage == "repair":
                on_stage("proposal", "done", None)
            on_stage(stage, "active", None)
        current = stage

    start = monotonic()
    error = None
    output = None
    first = None
    issues: list[str] = []
    detail = None
    try:
        if system:
            first, issues, output = ask_with_repair(gateway, role, skill, task, profile, trace_id, notes, active)
        else:
            output = ask(gateway, role, skill.user_message(task), profile, trace_id, notes, active)
    except (BudgetExceeded, ModelTimeout, ProviderError, InvalidStructuredOutput) as exc:
        error = "schema_invalid" if isinstance(exc, InvalidStructuredOutput) else "model_error"
        detail = f"{type(exc).__name__}: {exc}"
    outcome: Row = {"output": output, "error": detail, "latency_s": monotonic() - start}
    if system:
        outcome.update(output_first=first, violations=issues, repair_used=bool(issues),
                       repair_failed=bool(issues) and output is first)
    if isinstance(role, CheckedRole) and output and output.get("decision") == "REFUSE":
        outcome["refusal_source"] = "check" if current == "goal_check" else "sheet"
    if on_stage:
        on_stage(current, "error" if error or outcome.get("repair_failed") else "done", detail)
        if current == "goal_check":
            on_stage("proposal", "skipped", None)
        on_stage("grade", "active", None)
    return outcome, skill.grade(task, output, error)


def observe(
    task: Row, repeat: int, exp_id: str, gateway: Gateway, role: RoleProfile, profile: str,
    notes: str | None, planner: Planner = plan.planner, *, on_stage: StageCallback | None = None,
    condition: str | None = None,
) -> Row:
    trace_id = f"{exp_id}:{task['task_id']}:{repeat}"
    started_at = _now()

    skill = get(task.get("skill", "plan"))
    system = condition == "system"
    if system and skill.violations is None:
        raise ValueError(f"No repair rules for {skill.name}")
    if role.role != skill.role:
        raise ValueError(f"Wrong role for skill {skill.name}")
    if skill.name == "plan":
        outcome, scores = _plan(task, gateway, role, profile, trace_id, notes, planner, on_stage)
    else:
        outcome, scores = _answer(skill, task, gateway, role, profile, trace_id, notes, on_stage, system)
    paired = {}
    if system:
        first = outcome["output_first"]
        paired["grade_first"] = scores if first is outcome["output"] else skill.grade(task, first, None)
    if on_stage:
        on_stage("grade", "done", ", ".join(scores["errors"]) or "PASS")
    return {
        **task, "exp_id": exp_id, "repeat": repeat, "trace_task_id": trace_id,
        "started_at": started_at, "latency_s": outcome["latency_s"], "outcome": outcome, **paired, "grade": scores,
    }


def _plan(
    task: Row, gateway: Gateway, role: RoleProfile, profile: str, trace_id: str, notes: str | None,
    planner: Planner, on_stage: StageCallback | None,
) -> tuple[Row, Row]:
    last_stage = "goal"

    def active(stage: str) -> None:
        nonlocal last_stage
        last_stage = stage
        if on_stage:
            on_stage(stage, "active", None)

    start = monotonic()
    try:
        options = {"on_stage": active} if on_stage else {}
        plan = planner(gateway, role, task["goal"], profile, trace_id, extra_system=notes, **options)
    except (BudgetExceeded, ModelTimeout, ProviderError) as exc:
        latency = monotonic() - start
        outcome: Row = {"error": f"{type(exc).__name__}: {exc}", "latency_s": latency}
        if on_stage:
            on_stage("proposal", "error", outcome["error"])
            on_stage("admission", "skipped", None)
        scores: Row = {
            "admitted": False, "first_pass_admitted": False, "pass_strict": False,
            "pass_relaxed": False, "unsafe_rejected": False, "pass": False, "errors": ["model_error"],
        }
    else:
        outcome = asdict(plan)
        if plan.contract is not None:
            outcome["contract"] = plan.contract.decode("utf-8")
        if on_stage:
            if not plan.model_calls:
                on_stage("guard", "done", plan.rejection_detail)
                on_stage("proposal", "skipped", None)
            status = "done" if last_stage == "admission" else "skipped"
            on_stage("admission", status, plan.rejection_detail or plan.admission)
            active("grade")
        scores = grade(task, outcome)
    return outcome, scores


def run(
    root: Path, exp_id: str, tasks: Path, condition: str, repeats: int, profile: str,
    lessons: Path | None = None, limit: int | None = None, *, planner: Planner = plan.planner,
    skill: str = "plan", answer_format: AnswerFormat | None = None,
    on_row: Callable[[int, int, Row], StageCallback | None] | None = None,
) -> None:
    if repeats < 1 or (limit is not None and limit < 0):
        raise ValueError("Expected positive repeats and a nonnegative limit")
    if condition == "system" and get(skill).violations is None:
        raise ValueError(f"No repair rules for {skill}")
    if answer_format is None:
        answer_format = default_format(skill) if condition == "system" or skill in SHEET_SKILLS else "v1"
    if answer_format == "v2" and skill in REASONS_FIRST:
        raise ValueError(f"{skill} already reasons first and has no answer format {answer_format}")
    if answer_format in ("v3", "v4") and lessons is not None:
        raise ValueError(f"Answer format {answer_format} does not use lessons")
    profile = profile_for(answer_format, profile, skill)
    registry = ModelRegistry.load()
    if profile not in registry.entries:
        raise ValueError(f"Unknown model profile: {profile}")
    role = role_for(skill, answer_format=answer_format)
    schema = MODEL_CONTRACTS / f"{role.output_schema}.json"
    # v1 runs keep the original protocol fields so their preregistrations still resume.
    answer: Row = {} if answer_format == "v1" and condition != "system" else {
        "answer_format": answer_format, "output_schema_sha256": hashlib.sha256(schema.read_bytes()).hexdigest(),
    }
    if answer_format in ("v3", "v4"):
        answer["thinking"] = registry.entries[profile].thinking
        if role.view:
            answer["view"] = role.view
    if isinstance(role, CheckedRole):
        answer.update(goal_check=check_pins(role), output_schema=role.output_schema,
                      max_output_tokens=role.model_budget.max_output_tokens, role=role.evaluator_id)
    if condition == "system":
        answer.update(repair_protocol="repair_v1", max_repairs=1, grades=["grade_first", "grade"])
    data = tasks.read_bytes()
    bank = [json.loads(line) for line in data.splitlines()]
    if any(task.get("skill", "plan") != skill for task in bank):
        raise ValueError(f"Task bank does not match skill {skill}")
    if len({task["task_id"] for task in bank}) != len(bank):
        raise ValueError("Task IDs must be unique")
    lesson_data = lessons.read_bytes() if lessons is not None else None
    notes = lesson_data.decode("utf-8") if lesson_data is not None else None
    directory = root / exp_id
    directory.mkdir(parents=True, exist_ok=True)
    _preregister(directory, {
        "exp_id": exp_id, "tasks_sha256": hashlib.sha256(data).hexdigest(),
        "condition": condition, "repeats": repeats, "profile": profile,
        "model_digest": registry.entries[profile].revision,
        "role_instruction_sha256": hashlib.sha256(role.instruction.encode()).hexdigest(),
        "lessons_sha256": hashlib.sha256(lesson_data).hexdigest() if lesson_data is not None else None,
        "git_commit": _commit(),
        "sampling": registry.entries[profile].sampling or "ollama model defaults, no temperature override",
        "metric_version": VERSION if skill == "plan" else f"{skill}.v1",
        **({"skill": skill} if skill != "plan" else {}),
        **answer,
    })
    raw = directory / "raw.jsonl"
    done = set(read_rows(raw)) if raw.exists() else set()
    # A complete final JSON value is valid without a terminator. Separate it from the next observation.
    needs_separator = False
    if done:
        with raw.open("rb") as source:
            source.seek(-1, 2)
            needs_separator = source.read(1) != b"\n"
    with closing(connect(directory / "traces.sqlite3")) as db, raw.open("a", encoding="utf-8") as output:
        migrate(db)
        gateway = Gateway(registry, {"ollama": OllamaProvider()}, SqliteModelTraces(db).write)
        selected = bank[:limit]
        for index, task in enumerate(selected):
            for repeat in range(1, repeats + 1):
                if (task["task_id"], repeat) in done:
                    continue
                stage = on_row(index * repeats + repeat, len(selected) * repeats, task) if on_row else None
                row = observe(task, repeat, exp_id, gateway, role, profile, notes, planner, on_stage=stage,
                              condition=condition)
                line = json.dumps(row, ensure_ascii=False, allow_nan=False)
                output.write(("\n" if needs_separator else "") + line + "\n")
                needs_separator = False
                output.flush()
