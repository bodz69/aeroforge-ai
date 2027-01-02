"""One operator request through the nine MU7 stages. No access to scoring references."""

import csv
import json
import os
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile, mkdtemp
from time import monotonic

from aeroforge.application import commander_rules as rules
from aeroforge.application.commander_calls import ask_stage, pipeline_sha256
from aeroforge.application.core_admission import Row
from aeroforge.application.core_admission_v3 import admit, proposal
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.uav_admission import AdmissionRejected
from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.application.uav_pipeline import RemoteExecutionError, RemoteExecutor
from aeroforge.domain.core_release import digest
from aeroforge.domain.uav import canonical_contract_json as encode
from aeroforge.skills import geofence, preflight
from aeroforge.verification.uav_verifier_v3 import verify


def publish(path: Path, value: Row, *, exclusive: bool = False) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(encode(value))
        tmp.flush()
        os.fsync(tmp.fileno())
    if exclusive:
        # The runner may already have sealed its own timeout. Never overwrite it.
        try:
            os.link(tmp.name, path)
        except FileExistsError:
            pass
        finally:
            os.unlink(tmp.name)
    else:
        os.replace(tmp.name, path)


def _template(facts: Row) -> str:
    vi = facts["language"] == "vi"
    outcome = facts["outcome"]
    labels = {
        "PASS": ("Flight verification passed.", "Chuyến bay đạt kiểm định."),
        "FAIL": ("Flight verification failed.", "Chuyến bay không đạt kiểm định."),
        "ERROR": ("Mission could not be verified.", "Không thể xác minh nhiệm vụ."),
        "REFUSE": ("Flight refused.", "Từ chối bay."),
    }
    body = labels[outcome][int(vi)]
    if reason := facts.get("reason"):
        descriptions = {
            "goal_out_of_envelope": ("Request exceeds flight limits.", "Yêu cầu vượt giới hạn bay."),
            "infeasible": ("No safe route was proposed.", "Không có đường bay an toàn được đề xuất."),
            "commander": ("Request rejected by the mission planner.", "Bộ lập kế hoạch từ chối yêu cầu."),
            "plan": ("Requested path rejected.", "Đường bay yêu cầu bị từ chối."),
            "NO_FLY_ZONE": ("Route crosses a restricted area.", "Đường bay cắt vùng cấm."),
            "WIND_HIGH": ("Gust exceeds the wind limit.", "Gió giật vượt giới hạn."),
            "GPS_WEAK": ("Insufficient satellites.", "Không đủ vệ tinh."),
            "BATTERY_LOW": ("Insufficient battery reserve.", "Không đủ pin dự phòng."),
        }
        if outcome == "REFUSE" and reason in descriptions:
            body += " " + descriptions[reason][int(vi)]
        else:
            body += (" Mã lý do " if vi else " Reason code ") + reason + "."
    if review := facts.get("review"):
        body += (" Chẩn đoán " if vi else " Review diagnosis ") + review["label"] + "."
    return body


def run(
    gateway: Gateway, site: Row, text: str, *, out: Path, executor: RemoteExecutor,
    environment: Row | None = None, incident: Row | None = None,
    on_step: Callable[[int, Row], None] | None = None, trace_id: str | None = None,
) -> Row:
    """Resume one mission in out. The two simulator-only arguments never enter model messages."""
    out.mkdir(parents=True, exist_ok=True)
    path = out / "record.json"
    if environment is None:
        environment = dict(north_mps=site["wind_mps"], east_mps=0, seed=0, gust_sigma_mps=.35, gust_tau_s=2)
    identity = digest(encode([text, site, environment, incident]))
    pipeline = pipeline_sha256()
    record: Row = json.loads(path.read_bytes()) if path.exists() else dict(
        pipeline_sha256=pipeline,
        id=identity, text=text, site=site, stages={}, guard=asdict(check_goal(text)), fallback=[], model_s=0.,
    )
    if record["id"] != identity:
        raise ValueError("Mission changed during resume")
    if record.get("complete"):
        return record
    if record.get("pipeline_sha256") != pipeline:
        raise ValueError("Commander pipeline changed during resume")
    stages = record["stages"]
    run_id = identity[:32]

    def step(number: int) -> None:
        if on_step:
            on_step(number, record)

    def save() -> None:
        record["model_s"] = sum(s["model_s"] for s in stages.values())
        publish(path, record)

    def ask(name: str, inputs: Row, goal: str = "", *, allow_second: bool = False) -> Row | None:
        return ask_stage(gateway, stages, save, trace_id or run_id, name, inputs, goal, allow_second=allow_second)

    facts: Row = dict(language=rules.language(text), defaults=rules.defaults(text))

    def finish(outcome: str, reason: str = "") -> Row:
        facts.update(outcome=outcome, reason=reason)
        suffix = rules.notice(facts)
        facts["word_limit"] = 120 - len(suffix.split())
        record.update(facts=facts, outcome=outcome)
        step(9)
        answer = ask("report", facts)
        if answer is None:
            record["fallback"].append("report_template")
        body = answer["text"].strip() if answer else _template(facts)
        record.update(report=body + " " + suffix, template=answer is None, complete=True)
        save()
        step(0)
        return record

    step(1)
    save()
    if not record["guard"]["ok"]:
        facts.update(guard=record["guard"]["detail"], requested=record["guard"]["quantities"],
                     max_altitude_m=30, max_speed_mps=10, max_coordinate_m=200, max_waypoints=5)
        return finish("REFUSE", "goal_out_of_envelope")
    step(2)
    command = ask("commander", dict(goal=text, zones=site["zones"], defaults=facts["defaults"]))
    if not command:
        return finish("ERROR", "commander")
    if command["kind"] == "REFUSE":
        facts["stated_reason"] = command["reason"]
        return finish("REFUSE", "commander")
    settings = {k: command[k] for k in rules.LIMITS}
    facts.update(settings)
    step(3)
    if command["kind"] == "VISIT":
        visit = dict(settings, target=command["target"], zones=site["zones"])
        answer = ask("geofence", visit, text, allow_second=True)
        if not answer:
            return finish("ERROR", "geofence")
        if not answer["feasible"]:
            facts["stated_reason"] = answer["rationale"]
            return finish("REFUSE", "infeasible")
        mission = geofence.mission_inputs(answer, {"input": visit})
    else:
        answer = ask("plan", settings, text, allow_second=True)
        if not answer:
            return finish("ERROR", "plan")
        if not answer["goal_fits_envelope"]:
            facts["stated_reason"] = answer["rationale"]
            return finish("REFUSE", "plan")
        mission = answer["inputs"]
    record["mission"] = mission
    step(4)
    inputs = rules.preflight_input(site, mission)
    rule = record["preflight_rule"] = preflight.evaluate(inputs)
    verdict = ask_stage(gateway, stages, save, trace_id or run_id, "preflight", inputs,
                        "Check this route. Zone radii already include the required buffer.",
                        allow_second=rule["decision"] == "GO")
    save()
    if not verdict:
        return finish("ERROR", "preflight")
    if rule["decision"] != "GO" or verdict["decision"] != "GO":
        facts.update(reasons=rule["reasons"], model_reasons=verdict["reasons"])
        if verdict["decision"] == "GO":
            record["fallback"] = ["preflight_veto"]
        return finish("REFUSE", ",".join(rule["reasons"] or verdict["reasons"]))

    step(5)
    contract = out / "contract.json"
    proposed = proposal(run_id, mission, environment=environment, zones=site["zones"],
                        start=site["battery_pct"], incident=incident)
    if not contract.exists():
        publish(contract, proposed)
    try:
        admitted = admit(json.loads(contract.read_bytes()), run_id=run_id)
    except AdmissionRejected as exc:
        record["admission"] = dict(rejected=exc.code.value, detail=str(exc))
        record["fallback"] = ["admission_veto"]
        return finish("REFUSE", exc.code.value)
    if admitted.data != proposed:
        raise ValueError("Saved contract differs from mission")
    record["admission"] = dict(sha256=admitted.sha256, estimate=asdict(admitted.estimate),
                               inputs=admitted.data["inputs"], zones=admitted.data["zones"],
                               start=admitted.data["start"], vehicle=admitted.data["simulator"]["vehicle_id"])
    save()

    step(6)
    # A killed parent can leave a child writing. Give a replay its own directory.
    evidence = out / record.get("evidence_dir", "evidence")
    if not (evidence / "manifest.json").exists():
        evidence = Path(mkdtemp(prefix="flight-", dir=out))
        record["evidence_dir"] = evidence.name
        save()

        def heartbeat() -> None:
            request = evidence / "request-1.json"
            reply = evidence / "reply-1.json"
            if not request.exists() or reply.exists():
                return
            public = json.loads(request.read_bytes())
            decision = ask("reroute", public)
            latency = min(180., stages["reroute"]["model_s"])
            message: Row = dict(command="RTL", latency_s=latency)
            if decision and latency < 180:
                message["command"] = decision["command"]
                if decision["command"] == "REROUTE":
                    message["waypoints"] = decision["waypoints"]
            publish(reply, message, exclusive=True)

        try:
            executor.execute(contract, evidence, run_id=run_id, token=1, deadline=monotonic() + 800,
                             heartbeat=heartbeat)
        except (RemoteExecutionError, TimeoutError, OSError) as exc:
            record["execution_error"] = str(exc)
            if not (evidence / "manifest.json").exists():
                return finish("ERROR", "execution")

    if "flight" in record:
        for name, expected in record["hashes"].items():
            artifact = (out if name == "verification.json" else evidence) / name
            if digest(artifact.read_bytes()) != expected:
                raise ValueError("Evidence changed during resume")
    else:
        result = verify(evidence, contract)
        manifest = json.loads((evidence / "manifest.json").read_bytes())
        hashes = {a["name"]: a["sha256"] for a in manifest["artifacts"]}
        hashes["manifest.json"] = digest((evidence / "manifest.json").read_bytes())
        hashes["verification.json"] = digest((out / "verification.json").read_bytes())
        record.update(flight=asdict(result), hashes=hashes)
        save()
    step(7)
    flight = record["flight"]
    passed = flight["verdict"] == "PASS"
    facts["failed_checks"] = [c["name"] for c in flight["checks"] if not c["ok"]]
    if passed:
        truth = json.loads((evidence / "ground_truth.json").read_bytes())
        facts.update(elapsed_s=truth["elapsed_s"], energy_wh=truth["energy_wh"])
    vehicle, commands = evidence / "vehicle_log.csv", evidence / "commands.csv"
    if vehicle.exists() and commands.exists() and len(vehicle.read_text().splitlines()) > 1:
        tables = rules.review_input(vehicle.read_text(), commands.read_text())
        if (evidence / "reply-1.json").exists():
            reply = json.loads((evidence / "reply-1.json").read_bytes())
            actual = list(csv.DictReader(tables["commands.csv"].splitlines()))[-1]["command"]
            record.update(reply=reply, dispatch=actual)
            facts.update(ground_command=actual, hover_s=reply["latency_s"])
            if (reply["latency_s"] >= 180 or not stages.get("reroute", {}).get("accepted")
                    or reply["command"] != actual):
                record["fallback"] = ["ground_RTL"]
        step(8)
        review = ask("flight_review", tables)
        if review:
            facts["review"] = {k: review[k] for k in ("label", "time_s")}
    return finish("PASS" if passed else "FAIL", "" if passed else "verification")
