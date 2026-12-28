"""Run the No-AI vertical slice with the durable task worker."""

import argparse
import fcntl
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from threading import Event
from typing import TypedDict

from aeroforge.application import slice as steps
from aeroforge.application.tasks import TaskService
from aeroforge.domain.knowledge import TrustTier
from aeroforge.domain.task import TaskState
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.slice import SqliteSlice
from aeroforge.workers.runner import HandlerContext, run_worker

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "knowledge"


class SliceSummary(TypedDict):
    task_ids: list[str]
    artifact_hashes: dict[str, str]
    verdict: str
    lesson_id: str | None


def _record(context: HandlerContext, sql: str, parameters: tuple[object, ...]) -> None:
    def apply(connection: sqlite3.Connection) -> None:
        connection.execute(sql, parameters)

    context.record_effect("slice-result", apply=apply)


def _execute(context: HandlerContext, cas: FileSystemCAS) -> None:
    task_id = context.lease.task_id
    project, step = task_id.rsplit(":", 1)
    with closing(connect(context.database)) as connection:
        store = SqliteSlice(connection, cas, project)
        workflow_hash, workflow = store.load_workflow()
        match step:
            case "ingest":
                for uri, digest in workflow["documents"].items():
                    store.knowledge.ingest(
                        uri, store.read_blob(digest), TrustTier.OFFICIAL, {"fixture": uri},
                    )
            case "answer":
                versions, count = store.source_versions(workflow["documents"])
                answer = steps.answer_question(workflow["question"], store.knowledge, versions, count)
                digest = cas.put(steps.canonical_json(answer)).name
                _record(context, "UPDATE slice_runs SET answer_sha256 = ? WHERE project_id = ?", (digest, project))
            case "requirement":
                requirement = steps.freeze_requirement(workflow["question"])
                digest = cas.put(steps.canonical_json(requirement)).name
                context.record_effect(
                    "slice-result", apply=lambda db: store.freeze(db, store.requirement_id, digest),
                )
            case "proposal":
                requirement_hash, requirement = store.load_requirement()
                answer_hash, answer = store.load_answer()
                proposal = steps.render_proposal(answer, requirement)
                store.finalize_artifact("proposal", task_id, proposal, [requirement_hash, answer_hash])
            case "test":
                evidence, results = steps.build_evidence(store)
                inputs = [workflow_hash, store.load_requirement()[0], store.load_answer()[0]]
                if results["source_integrity"]:
                    inputs.extend(workflow["documents"].values())
                if results["proposal_integrity"]:
                    inputs.append(store.artifact("proposal").content_sha256)
                store.finalize_artifact("evidence", task_id, evidence, inputs)
            case "verify":
                verification = steps.verify_evidence(store)
                _record(
                    context, "UPDATE slice_runs SET verification_json = ? WHERE project_id = ?",
                    (steps.canonical_json(asdict(verification)).decode("utf-8"), project),
                )
            case "lesson":
                if store.load_verification().verdict == "PASS":
                    _save_lesson(context, store, workflow)
            case "review":
                verification = store.load_verification()
                steps.require_independent_reviewer(workflow["producer"], workflow["reviewer"])
                _record(
                    context, "INSERT INTO reviews (task_id, reviewer, verdict, findings_json) VALUES (?, ?, ?, ?)",
                    (f"{project}:proposal", workflow["reviewer"],
                     "APPROVE" if verification.verdict == "PASS" else "REJECT",
                     steps.canonical_json(verification.findings).decode("utf-8")),
                )
            case _:
                raise ValueError(f"Unknown slice step {step}")


def _save_lesson(context: HandlerContext, store: SqliteSlice, workflow: steps.Workflow) -> None:
    _, answer = store.load_answer()
    evidence = store.artifact("evidence")
    refs = [
        {"version_id": store.resolve(quote).source_version_id, "sha256": quote["sha256"]}
        for quote in answer
    ]
    refs.append({
        "version_id": f"{evidence.artifact_id}@{evidence.revision}", "sha256": evidence.content_sha256,
    })
    _record(
        context,
        """INSERT INTO lesson_candidates
           (lesson_id, status, claim, source_refs_json, scope, confidence, created_by, review_required, regression_suite)
           VALUES (?, 'CANDIDATE', ?, ?, ?, 1.0, ?, 1, 'vertical-slice-v1')""",
        (context.lease.task_id, answer[0]["quote"], steps.canonical_json(refs).decode("utf-8"),
         workflow["question"], workflow["producer"]),
    )


def _run_tasks(database: Path, cas: FileSystemCAS, store: SqliteSlice) -> list[str]:
    stop = Event()
    task_ids = [f"{store.project}:{step}" for step in steps.STEPS]
    with ThreadPoolExecutor(max_workers=1) as executor:
        worker = executor.submit(
            run_worker, database, "slice", lambda context: _execute(context, cas),
            stop_event=stop, lease_s=4.0, poll_s=0.05,  # A killed run resumes after the lease. Half of it covers a busy disk.
        )
        try:
            for step, task_id in zip(steps.STEPS, task_ids, strict=True):
                store.schedule(step)
                while (state := store.tasks.get(task_id).state) is not TaskState.COMPLETED:
                    if state is TaskState.VERIFYING:
                        TaskService(store.tasks).change_state(task_id, TaskState.COMPLETED, "slice")
                        break
                    if worker.done():
                        worker.result()
                        raise RuntimeError("Slice worker stopped before completing its tasks")
                    if state in (TaskState.FAILED, TaskState.DEAD_LETTER, TaskState.CANCELLED):
                        (error,) = store.connection.execute(
                            "SELECT last_error FROM tasks WHERE id = ?", (task_id,),
                        ).fetchone()
                        raise RuntimeError(f"Slice task {step} ended in {state}: {error}")
                    stop.wait(0.05)
        finally:
            stop.set()
    return task_ids


def run_slice(
    data_dir: str | Path,
    question: str,
    *,
    producer: str = "slice-producer",
    reviewer: str = "slice-reviewer",
    fixtures: Path = FIXTURES,
) -> SliceSummary:
    steps.require_independent_reviewer(producer, reviewer)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    database = data_dir / "slice.sqlite3"
    cas = FileSystemCAS(data_dir)
    with (data_dir / "slice.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        documents = {
            f"fixture://knowledge/{path.name}": cas.put(path.read_bytes()).name
            for path in sorted(fixtures.iterdir()) if path.is_file()
        }
        if not documents:
            raise ValueError("No trusted knowledge fixtures found")
        workflow = steps.Workflow(question=question, documents=documents, producer=producer, reviewer=reviewer)
        digest = cas.put(steps.canonical_json(workflow)).name
        project = f"slice-{digest}"
        with closing(connect(database)) as connection:
            migrate(connection)
            store = SqliteSlice(connection, cas, project)
            store.initialize(digest)
            task_ids = _run_tasks(database, cas, store)
            verdict = store.load_verification().verdict
            return SliceSummary(
                task_ids=task_ids,
                artifact_hashes={
                    name: store.artifact(name).content_sha256 for name in ("proposal", "evidence")
                },
                verdict=verdict,
                lesson_id=f"{project}:lesson" if verdict == "PASS" else None,
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    run = parser.add_subparsers(dest="command", required=True).add_parser("run")
    run.add_argument("--data-dir", required=True, type=Path)
    run.add_argument("--question", required=True)
    args = parser.parse_args()
    summary = run_slice(args.data_dir, args.question)
    print(json.dumps(summary, sort_keys=True))
    return 0 if summary["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
