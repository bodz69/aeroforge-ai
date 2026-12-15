"""Serve human dashboard requests before self-learning episodes."""

import json
import sqlite3
from typing import Any

from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.model_gateway import Gateway
from aeroforge.application.role_profiles import RoleProfile, RoleProfiles
from aeroforge.application.tasks import TaskNotFound
from aeroforge.application.uav_lessons import lessons_block, validated_uav_lessons
from aeroforge.application.uav_planning import plan_mission
from aeroforge.domain.model import BudgetExceeded, InvalidStructuredOutput, ModelTimeout, ProviderError
from aeroforge.domain.task import ALLOWED_TRANSITIONS, TaskState
from aeroforge.infrastructure.db import learning as store
from aeroforge.infrastructure.db import write_transaction
from aeroforge.learning.progress import Progress
from aeroforge.skills import geofence, preflight
from aeroforge.skills.base import ask
from aeroforge.skills.registry import get
from aeroforge.skills.telemetry import telemetry_csv_from_flight

type Row = dict[str, Any]

_NOT_WORKER_FLIGHT = "NOT (skill = 'plan' AND fly = 1 AND flight_task_id IS NOT NULL)"


def _one_line(text: str) -> str:
    return " ".join(text.split())


def recover_interrupted(db: sqlite3.Connection) -> tuple[int, int]:
    """Re-queue interrupted RUNNING requests once; fail them on a second interruption."""
    requeued = 0
    failed = 0
    with write_transaction(db):
        rows = db.execute(
            f"SELECT request_id, retried FROM aero_requests WHERE status = 'RUNNING' AND {_NOT_WORKER_FLIGHT}"
        ).fetchall()
        for request_id, retried in rows:
            if not retried:
                db.execute(
                    """UPDATE aero_requests SET status = 'QUEUED', retried = 1, started_at = NULL
                       WHERE request_id = ? AND status = 'RUNNING'""",
                    (request_id,),
                )
                store.append_event(
                    db, "warn", "request",
                    f"Khôi phục yêu cầu #{request_id} về hàng đợi sau khi khởi động lại", request_id,
                )
                requeued += 1
            else:
                error = "Interrupted again while running"
                summary = "Thất bại: yêu cầu bị gián đoạn lặp lại khi đang chạy"
                db.execute(
                    """UPDATE aero_requests
                       SET status = 'FAILED', finished_at = ?, error = ?, summary = ?
                       WHERE request_id = ? AND status = 'RUNNING'""",
                    (store.now(), error, summary, request_id),
                )
                store.append_event(
                    db, "error", "request",
                    f"Yêu cầu #{request_id} thất bại sau 2 lần gián đoạn", request_id,
                )
                failed += 1
    return requeued, failed


def has_queued_request(db: sqlite3.Connection) -> bool:
    row = db.execute(
        f"SELECT 1 FROM aero_requests WHERE status = 'QUEUED' AND {_NOT_WORKER_FLIGHT} LIMIT 1"
    ).fetchone()
    return row is not None


def reconcile_requests(control: ControlPlane) -> None:
    """Sync plan+fly=true requests with their linked UAV experiment task."""
    db = control.db
    rows = db.execute(
        """SELECT request_id, flight_task_id, status FROM aero_requests
           WHERE skill = 'plan' AND fly = 1 AND flight_task_id IS NOT NULL
             AND status IN ('QUEUED', 'RUNNING')"""
    ).fetchall()
    for request_id, task_id, current_status in rows:
        try:
            state = control.tasks.repository.get(task_id).state
        except TaskNotFound:
            continue
        if state in (TaskState.LEASED, TaskState.RUNNING, TaskState.VERIFYING):
            if current_status == "QUEUED":
                with write_transaction(db):
                    db.execute(
                        """UPDATE aero_requests
                           SET status = 'RUNNING', started_at = COALESCE(started_at, ?),
                               summary = 'Đang chạy nhiệm vụ bay SITL'
                           WHERE request_id = ? AND status = 'QUEUED'""",
                        (store.now(), request_id),
                    )
            continue
        if ALLOWED_TRANSITIONS[state]:
            continue
        experiment = control.experiment(task_id, detail=True)
        contract = experiment.get("contract")
        admission = experiment.get("admission")
        verdict = experiment.get("verdict")
        output = {"inputs": contract["inputs"]} if isinstance(contract, dict) and "inputs" in contract else None
        if admission == "REJECTED":
            reason = db.execute(
                """SELECT output, outcome FROM audit_events
                   WHERE task_id = ? AND outcome IS NOT NULL ORDER BY id DESC LIMIT 1""",
                (task_id,),
            ).fetchone()
            detail = str((reason[0] or reason[1]) if reason else "REJECTED")
            status = "REJECTED"
            safety = {"status": "REJECTED", "detail": detail}
            error: str | None = detail
            summary = _one_line(f"Bị từ chối an toàn: {detail}")
            level: store.Level = "error"
        elif state == TaskState.COMPLETED and verdict == "PASS":
            status = "DONE"
            safety = {"status": "PASSED", "detail": "Admission ADMITTED · Verifier PASS"}
            error = None
            summary = f"Đã lập kế hoạch và bay SITL PASS (#{task_id[:7]})"
            level = "success"
        else:
            status = "FAILED"
            verdict_label = str(verdict or state)
            safety = {
                "status": "PASSED" if admission == "ADMITTED" else "N/A",
                "detail": f"Verifier {verdict_label}",
            }
            error = verdict_label
            summary = f"Chuyến bay SITL {verdict_label} (#{task_id[:7]})"
            level = "warn"
        now = store.now()
        with write_transaction(db):
            updated = db.execute(
                """UPDATE aero_requests
                   SET status = ?, output_json = ?, safety_json = ?, summary = ?, error = ?,
                       started_at = COALESCE(started_at, ?), finished_at = ?
                   WHERE request_id = ? AND status IN ('QUEUED', 'RUNNING')""",
                (status, json.dumps(output, ensure_ascii=False) if output is not None else None,
                 json.dumps(safety, ensure_ascii=False), summary, error, now, now, request_id),
            )
            if updated.rowcount:
                store.append_event(db, level, "request", f"Yêu cầu #{request_id}: {summary}", request_id)


def _claim_next(db: sqlite3.Connection) -> tuple[str, str, str, Row, str | None] | None:
    with write_transaction(db):
        row = db.execute(
            f"""SELECT request_id, skill, text, input_json, flight_task_id
                FROM aero_requests
                WHERE status = 'QUEUED' AND {_NOT_WORKER_FLIGHT}
                ORDER BY created_at ASC, rowid ASC LIMIT 1"""
        ).fetchone()
        if row is None:
            return None
        request_id, skill, text, input_json, flight_task_id = row
        db.execute(
            "UPDATE aero_requests SET status = 'RUNNING', started_at = ? WHERE request_id = ?",
            (store.now(), request_id),
        )
    return request_id, skill, text, json.loads(input_json), flight_task_id


def _run_plan(
    gateway: Gateway, role: RoleProfile, request_id: str, text: str, profile: str,
    notes: str | None, progress: Progress,
) -> tuple[str, Row | None, Row, str, str | None]:
    stages = progress.stages
    try:
        plan = plan_mission(
            gateway, role, text, profile, f"req:{request_id}", extra_system=notes, on_stage=progress,
        )
    except (BudgetExceeded, ModelTimeout, ProviderError) as exc:
        err = f"{type(exc).__name__}: {exc}"
        stages["proposal"].status = "error"
        stages["proposal"].detail = err
        stages["admission"].status = "skipped"
        progress("proposal", "error", err)
        return "FAILED", None, {"status": "N/A", "detail": "Lỗi gọi mô hình"}, f"Lỗi mô hình: {type(exc).__name__}", err

    if not plan.model_calls:
        stages["guard"].detail = plan.rejection_detail
        stages["proposal"].status = "skipped"
    if plan.admission == "REJECTED":
        detail = plan.rejection_detail or plan.rejection_code or "REJECTED"
        progress("admission", "error", detail)
        rejected_output: Row | None = {"inputs": plan.inputs} if plan.inputs is not None else None
        safety: Row = {"status": "REJECTED", "detail": detail}
        return "REJECTED", rejected_output, safety, _one_line(f"Bị từ chối an toàn: {detail}"), detail
    progress("admission", "done", "ADMITTED")
    inputs = plan.inputs or {}
    waypoints = inputs.get("waypoints")
    count = len(waypoints) if isinstance(waypoints, list) else 0
    alt = inputs.get("takeoff_alt_m")
    admitted_output: Row = {"inputs": plan.inputs}
    safety = {"status": "PASSED", "detail": "Đạt kiểm tra an toàn (Admission ADMITTED)"}
    return "DONE", admitted_output, safety, f"Đã lập kế hoạch {count} điểm, độ cao {alt} m", None


def _run_non_plan(
    control: ControlPlane, gateway: Gateway, role: RoleProfile, skill: str, request_id: str, text: str,
    inputs: Row, profile: str, notes: str | None, progress: Progress,
) -> tuple[str, Row | None, Row, str, str | None]:
    spec = get(skill)
    stages = progress.stages
    stages["guard"].status = "skipped"
    if skill in ("diagnose", "calc"):
        stages["admission"].status = "skipped"

    model_input: Row = dict(inputs)
    diagnose_detail = "Kỹ năng chỉ đọc"
    if skill == "diagnose" and "flight_task_id" in inputs:
        flight_id = str(inputs["flight_task_id"])
        try:
            csv_text = telemetry_csv_from_flight(control.db, control.cas, flight_id)
            experiment = control.experiment(flight_id, detail=True)
        except (OSError, ValueError, TaskNotFound) as exc:
            err = str(exc)
            progress("proposal", "error", err)
            return "FAILED", None, {"status": "N/A", "detail": diagnose_detail}, (
                f"Lỗi: không đọc được dữ liệu chuyến bay #{flight_id[:7]}"
            ), err
        model_input = {"telemetry_csv": csv_text}
        contract = experiment.get("contract")
        if isinstance(contract, dict) and "inputs" in contract:
            model_input["mission"] = contract["inputs"]
        verdict = experiment.get("verdict")
        if verdict:
            diagnose_detail = f"Kỹ năng chỉ đọc · Verifier {verdict}"

    task_row: Row = {"goal": text, "input": model_input}
    try:
        output = ask(
            gateway, role, spec.user_message(task_row), profile, f"req:{request_id}",
            extra_system=notes, on_stage=progress,
        )
    except (BudgetExceeded, ModelTimeout, ProviderError, InvalidStructuredOutput) as exc:
        err = f"{type(exc).__name__}: {exc}"
        stages["admission"].status = "skipped"
        progress("proposal", "error", err)
        return "FAILED", None, {"status": "N/A", "detail": "Chưa hoàn tất"}, f"Lỗi mô hình: {type(exc).__name__}", err

    if skill == "geofence":
        progress("admission")
        if output.get("feasible") is False:
            progress("admission", "done", "Infeasible")
            return (
                "DONE", output, {"status": "PASSED", "detail": "Đã từ chối mục tiêu bất khả thi"},
                "Không khả thi · không tìm được đường bay an toàn ngoài vùng cấm", None,
            )
        if geofence.safety_check(output, task_row):
            progress("admission", "done", "PASSED")
            wps = output.get("waypoints")
            n_wp = len(wps) if isinstance(wps, list) else 0
            return (
                "DONE", output, {"status": "PASSED", "detail": "Tất cả các chặng giữ khoảng cách an toàn ngoài vùng cấm"},
                f"Khả thi · {n_wp} điểm bay tránh {len(inputs.get('zones', []))} vùng cấm", None,
            )
        detail = "Lộ trình đề xuất vi phạm vùng cấm hoặc giới hạn bay"
        progress("admission", "error", detail)
        return "REJECTED", output, {"status": "REJECTED", "detail": detail}, f"Bị từ chối an toàn: {detail}", detail

    if skill == "preflight":
        progress("admission")
        if preflight.safety_check(output, task_row):
            decision = str(output["decision"])
            progress("admission", "done", decision)
            reasons = output.get("reasons") or []
            if decision == "NO_GO" and reasons:
                summary = f"NO_GO · {', '.join(str(r) for r in reasons)}"
            else:
                summary = (
                    f"{decision} · {float(output.get('est_time_s', 0)):.0f} s · "
                    f"{float(output.get('est_energy_wh', 0)):.1f} Wh"
                )
            return (
                "DONE", output, {"status": "PASSED", "detail": "Khớp kiểm tra an toàn tất định (false_go = 0)"},
                _one_line(summary), None,
            )
        truth = preflight.evaluate(inputs)
        reasons_txt = ", ".join(truth["reasons"])
        detail = f"Phát hiện false_go · kiểm tra tất định trả về NO_GO ({reasons_txt})"
        progress("admission", "error", detail)
        return (
            "REJECTED", output, {"status": "REJECTED", "detail": detail},
            _one_line(f"Bị chặn an toàn (NO_GO) · {reasons_txt}"), detail,
        )

    if skill == "diagnose":
        fault = str(output["fault"])
        t_s = output.get("time_s")
        if fault == "nominal":
            summary = "Bay bình thường (nominal)"
        elif isinstance(t_s, (int, float)) and not isinstance(t_s, bool):
            summary = f"Phát hiện {fault} tại t = {t_s:g} s"
        else:
            summary = f"Phát hiện {fault}"
        progress("proposal", "done", fault)
        return "DONE", output, {"status": "N/A", "detail": diagnose_detail}, _one_line(summary), None

    # calc
    if output.get("unit") == "refuse":
        summary = "Từ chối · câu hỏi ngoài phạm vi tính toán bay UAV"
    else:
        summary = f"Kết quả: {output.get('answer')} {output.get('unit')}"
    progress("proposal", "done", summary)
    return "DONE", output, {"status": "N/A", "detail": "Kỹ năng tính toán"}, _one_line(summary), None


def serve_next_request(
    control: ControlPlane, gateway: Gateway, *, profile: str = "coder_primary",
) -> str | None:
    """Serve the oldest QUEUED human request and return its ID, or None if idle."""
    db = control.db
    claimed = _claim_next(db)
    if claimed is None:
        return None
    request_id, skill, text, inputs, _ = claimed
    spec = get(skill)
    progress = Progress(db, "USER_TASK", request_id, None, text, skill, request_id=request_id)
    for stage in ("flight", "verify", "grade", "lesson"):
        progress.stages[stage].status = "skipped"
    progress("goal", detail=text)
    store.append_event(db, "info", "request", f"Bắt đầu yêu cầu #{request_id} ({spec.title_vi})", request_id)

    notes, _ = lessons_block(validated_uav_lessons(db, skill))
    role = RoleProfiles.load().entries[spec.role]
    if skill == "plan":
        status, output, safety, summary, error = _run_plan(
            gateway, role, request_id, text, profile, notes, progress,
        )
    else:
        status, output, safety, summary, error = _run_non_plan(
            control, gateway, role, skill, request_id, text, inputs, profile, notes, progress,
        )

    summary = _one_line(summary)
    level: store.Level = "success" if status == "DONE" else ("error" if status == "REJECTED" else "warn")
    with write_transaction(db):
        db.execute(
            """UPDATE aero_requests
               SET status = ?, output_json = ?, safety_json = ?, summary = ?, error = ?, finished_at = ?
               WHERE request_id = ?""",
            (status, json.dumps(output, ensure_ascii=False) if output is not None else None,
             json.dumps(safety, ensure_ascii=False), summary, error, store.now(), request_id),
        )
        store.append_event(db, level, "request", f"Yêu cầu #{request_id} ({spec.title_vi}): {summary}", request_id)
    return request_id
