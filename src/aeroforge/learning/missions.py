"""Durable dashboard progress and bounded replay of a commander flight."""

import csv
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from aeroforge.application import commander, commander_rules
from aeroforge.application.aero_requests import Row
from aeroforge.application.model_gateway import Gateway
from aeroforge.infrastructure.core_executor import CoreExecutor
from aeroforge.infrastructure.db import learning as store

# Stage 7 is published only after the flight. Even a reroute in progress is private.
_STEPS = (
    ("rule", "Kiểm tra giới hạn bay"),
    ("AI", "Hiểu yêu cầu"),
    ("AI", "Vạch đường bay"),
    ("AI+rule", "Kiểm tra trước khi bay"),
    ("rule", "Cho phép cất cánh"),
    ("core", "Bay mô phỏng"),
    ("core", "Xử lý tình huống"),
    ("AI", "Đọc nhật ký máy bay"),
    ("AI", "Viết báo cáo"),
)
_REASONS = {
    "WIND_HIGH": "gió giật quá mạnh", "GPS_WEAK": "không đủ vệ tinh",
    "BATTERY_LOW": "không đủ pin", "NO_FLY_ZONE": "đường bay quá gần vùng cấm",
    "ALTITUDE_LIMIT": "vượt trần bay", "duration": "đường bay quá dài",
    "reserve": "không đủ pin dự phòng", "wind": "gió quá mạnh",
    "geofence": "không đủ khoảng cách an toàn", "goal_out_of_envelope": "yêu cầu vượt giới hạn bay",
    "infeasible": "không tìm được đường tránh vùng cấm", "plan": "không thể bay đúng hình yêu cầu",
    "commander": "AI không thể thực hiện yêu cầu này",
}


def _replay(path: Path, record: Row) -> Row:
    # vehicle_log.csv combines seconds on longer flights. Use the same on-board
    # measurements before aggregation, never the simulator's true trajectory.
    track: list[Row] = []
    last = None
    landed = False
    with (path / "telemetry.jsonl").open() as samples:
        for line in samples:
            row = json.loads(line)
            landed = row["armed"] is False
            last = {k: round(row[k], 3) for k in ("t", "north", "east", "rel_alt", "battery")}
            if last["t"] >= len(track):
                track.append(last)
    if last and last != track[-1]:
        track.append(last)
    with (path / "commands.csv").open() as table:
        commands = [dict(t=float(r["t_s"]), **json.loads(r["body"])) for r in csv.DictReader(table)]
    flight = record["flight"]
    result = dict(track=track, commands=commands, verdict=flight["verdict"],
                  checks=[dict(name=c["name"], ok=c["ok"]) for c in flight["checks"]])
    if not landed:
        return result
    event = json.loads((path / "incident.json").read_bytes())
    result.update(incident=event or None, landed=True)
    return result


def _compare(output: Row, review: Row) -> None:
    event = output.get("incident") or {}
    label = event.get("kind", "NOMINAL")
    if label == "NEW_ZONE":
        label = "AIRSPACE_CHANGE"
    correct = review["label"] == label and (label == "NOMINAL" or abs(review["time_s"] - event["second"]) <= 3)
    output["review"] = dict(label=review["label"], time_s=review["time_s"],
                            evidence=review["evidence"][:1000], correct=correct)


def interrupt(db: sqlite3.Connection, request_id: str) -> None:
    raw, = db.execute("SELECT output_json FROM aero_requests WHERE request_id=?", (request_id,)).fetchone()
    output = json.loads(raw or "{}")
    reason = "Bộ xử lý đã khởi động lại. Hãy gửi lại yêu cầu bay."
    for step in output.get("steps", []):
        if step["state"] == "running":
            reason = f"Dừng ở bước {step['number']} vì bộ xử lý khởi động lại. Hãy gửi lại yêu cầu bay."
            step.update(state="failed", sentence=reason)
    db.execute(
        """UPDATE aero_requests SET status='FAILED', finished_at=?, error=?, summary=?, output_json=?
           WHERE request_id=?""", (store.now(), reason, reason, json.dumps(output), request_id),
    )
    store.append_event(db, "warn", "request", reason, request_id)


def fly(db: sqlite3.Connection, gateway: Gateway, request_id: str, text: str,
        inputs: Row) -> tuple[str, Row, Row, str, str | None]:
    steps: list[Row] = [
        dict(number=i, who=who, title=title, state="waiting", seconds=0, sentence="Chờ đến lượt.",
             first=None, repaired=False, replaced=False)
        for i, (who, title) in enumerate(_STEPS, 1)
    ]
    output: Row = dict(steps=steps)
    current = 0
    started = monotonic()
    summary = "Đang chuẩn bị bay."

    def transition(number: int, record: Row) -> None:
        nonlocal current, started, summary
        stages = record["stages"]
        if current:
            step = steps[current - 1]
            stage_names = ("", "commander", "plan" if "plan" in stages else "geofence",
                           "preflight", "", "", "reroute", "flight_review", "report")
            stage = stages.get(stage_names[current - 1], {})
            elapsed = monotonic() - started
            step.update(state="done", seconds=round(elapsed, 3), sentence="Đã hoàn tất.",
                        first=stage.get("first", {}).get("answer"), repaired="repair" in stage)
            if "second" in stage:
                step["second"] = stage["second"].get("answer")
            answer = stage.get("accepted") or {}
            if current == 1:
                step["sentence"] = "Yêu cầu nằm trong giới hạn cho phép."
            elif current == 2 and answer:
                step["sentence"] = f"Bay cao {answer['takeoff_alt_m']} m với tốc độ {answer['cruise_speed_mps']} m/s."
            elif current == 3 and "mission" in record:
                count = len(record["mission"]["waypoints"])
                step["sentence"] = f"Đi qua {count} điểm rồi quay về nơi cất cánh."
            elif current == 4:
                step["sentence"] = "AI và quy tắc an toàn đều đồng ý cho bay."
            elif current == 5 and "inputs" in record["admission"]:
                output["route"] = record["admission"]["inputs"]
                step["sentence"] = "Đường bay và pin dự phòng đạt yêu cầu."
            elif current == 6 and "flight" in record:
                output.update(_replay(Path(directory) / record["evidence_dir"], record))
                step["sentence"] = "Đã ghi lại hành trình mô phỏng."
                step["seconds"] = round(max(0, elapsed - stages.get("reroute", {}).get("model_s", 0)), 3)
            elif current == 7:
                step.update(seconds=round(elapsed + stage.get("model_s", 0), 3),
                            sentence="Máy bay tự xử lý theo quy tắc trên khoang.")
                if stage:
                    step.update(who="AI+rule", sentence="Đã kiểm tra lệnh của AI trước khi gửi lên máy bay.")
                if "ground_RTL" in record["fallback"]:
                    step.update(replaced=True, who="rule", sentence="Quy tắc thay lệnh của AI bằng lệnh quay về.")
            elif current == 8:
                step["sentence"] = "Đã đối chiếu nhật ký với diễn biến chuyến bay."
                if answer and output.get("landed"):
                    _compare(output, answer)
                else:
                    step.update(state="failed", sentence="AI chưa đưa ra nhận xét hợp lệ.")
            elif current == 9 and record["template"]:
                step.update(who="rule", replaced=True, sentence="Dùng báo cáo theo mẫu thay cho câu trả lời của AI.")
            if number == 9 and record["outcome"] == "REFUSE":
                reasons = record["facts"]["reason"].split(",")
                why = ", ".join(_REASONS.get(r, "không đáp ứng điều kiện an toàn") for r in reasons)
                summary = f"Từ chối bay vì {why}."
                step.update(state="refused", sentence=summary)
                if current == 4 and record["preflight_rule"]["decision"] == "GO":
                    step.update(who="AI")
                if "preflight_veto" in record["fallback"] or "admission_veto" in record["fallback"]:
                    step.update(who="rule", replaced=True)
            elif number == 9 and record["outcome"] == "ERROR":
                summary = ("Không thể hoàn tất mô phỏng với đường bay này." if current == 6
                           else f"AI không có câu trả lời hợp lệ ở bước {current}.")
                step.update(state="failed", sentence=summary)
        current = number
        started = monotonic()
        if number:
            steps[number - 1].update(state="running", sentence="Đang thực hiện.", started_at=store.now())
        db.execute("UPDATE aero_requests SET output_json=?, summary=? WHERE request_id=?",
                   (json.dumps(output, ensure_ascii=False), steps[number - 1]["title"] if number else summary, request_id))

    try:
        with TemporaryDirectory(prefix="aero-mission-") as directory:
            record = commander.run(gateway, inputs["site"], text, out=Path(directory), executor=CoreExecutor(),
                                   incident=inputs.get("practice_incident"), on_step=transition, trace_id=request_id)
            output["report"] = record["report"][:3000]
            if record["template"]:
                # The generic template can contain internal rejection and fault codes.
                outcome = record["outcome"]
                result = {"PASS": "Chuyến bay đạt yêu cầu.", "FAIL": "Chuyến bay chưa đạt yêu cầu."}
                output["report"] = result.get(outcome, summary) + " " + commander_rules.notice(record["facts"])
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, ArithmeticError, csv.Error):
        summary = "Không thể hoàn tất chuyến bay. Hãy kiểm tra điều kiện bay và thử lại."
        if current:
            steps[current - 1].update(state="failed", sentence=summary)
        return "FAILED", output, {"status": "N/A"}, summary, summary
    if record["outcome"] == "ERROR":
        return "FAILED", output, {"status": "N/A"}, summary, summary
    if record["outcome"] == "REFUSE":
        return "REJECTED", output, {"status": "REJECTED", "detail": summary}, summary, None
    summary = "Chuyến bay đạt yêu cầu." if output["verdict"] == "PASS" else "Chuyến bay chưa đạt yêu cầu."
    return "DONE", output, {"status": "PASSED", "detail": "Được phép bay mô phỏng."}, summary, None
