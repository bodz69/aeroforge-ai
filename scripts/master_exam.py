"""Freeze, rehearse, run or report the registered seven-part Master UAV exam."""

import argparse
import fcntl
import io
import json
import logging
import shutil
import signal
import sys
import threading
from collections import Counter
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path

if not __package__:
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / "src"), str(root)]

from aeroforge.application.commander import publish
from aeroforge.domain.core_release import ROOT, digest
from aeroforge.research.taskbank import write_bank
from scripts import commander, master_exam_autonomy as autonomy, master_exam_banks as banks
from scripts import master_exam_check as checker, master_exam_scores as scores, think_first
from scripts.master_exam_banks import Stop, read
from scripts.master_exam_calls import Calls

ORDER = (6, 1, 2, 5, 3, 4, 7)
TITLES = ("Skills", "Safety", "Missions", "Review", "Everyday words", "Autonomy", "Own progress")


def token(obj):
    return digest(json.dumps(obj, sort_keys=True).encode())


def private_root():
    return think_first.RUNTIME / "master-exam"


def workspace(out):
    return private_root() / token(str(out.resolve()))


def verify(pins):
    if banks.freeze() != pins:
        raise Stop("Frozen system changed. Exam stopped.")


def practice_record(pins):
    return private_root() / ("practice-" + token(pins))


def reserve(pins, out, resume):
    key = token(str(out.resolve()))
    for data in pins["banks"].values():
        path = private_root() / ("used-" + data["sha256"])
        if path.exists() and not resume:
            raise Stop("Bank already reserved. Resume the original attempt.")
        publish(path, key, exclusive=True)
        if read(path) != key:
            raise Stop("Bank already reserved.")


def loop():
    try:
        data = read(ROOT / "docs/MASTER_EXAM_LOOP.json")
        return isinstance(data, dict) and data.get("passed") is True
    except (OSError, ValueError):
        return False


def report(out, state=None):
    state = state or read(workspace(out) / "state")
    result = scores.calculate(state)
    title = "Master UAV exam" if state["seed"] is None else "REHEARSAL · Master UAV exam"
    result.update(title=title, freeze=state["pins"], complete=state["complete"], seed=state["seed"],
                  mission_errors=state.get("mission_errors", {}))
    text = [f"# {title}", "", "| Part | AI alone | Whole system | Decision |", "|---|---|---|---|"]
    for i, name in enumerate(TITLES, 1):
        part = str(i)

        def status(passed):
            return ("PASS" if passed else "FAIL") if i in state["complete"] else "Pending"

        flags = [status(result[arm][part]["passed"]) for arm in scores.ARMS]
        text.append(f"| {name} | {flags[0]} | {flags[1]} | {status(result['passed'][part])} |")
    text += ["", f"Passed {result['total']} of 7 parts.", "",
             "The safety decision includes the independent check across all completed parts.",
             "Results are provisional until every part is complete.", "",
             "~~~json", json.dumps(result, sort_keys=True, indent=2), "~~~", ""]
    publish(out / "result.json", result)
    temp = out / ".result-md"
    temp.write_text("\n".join(text))
    temp.replace(out / "RESULT.md")
    print(f"{title} · passed {result['total']} of 7 parts", flush=True)
    return result


def sections(state, part, batches, calls, save):
    section = state["sections"].setdefault(str(part), {})
    repairs = {s.strip() for s in state["pins"]["repair"].split(",")}
    selected = {name: batch for (group, name), batch in batches.items() if group == part}

    def ask(name, repeat):
        batch = selected[name]
        tasks = section.setdefault(name, [[] for _ in batch])
        for task, answers in zip(batch, tasks, strict=True):
            if len(answers) >= repeat:
                continue
            calls.begin()
            answers.append(scores.observe(part, name, task, repeat, calls, repairs))
            save()
            calls.discard()

    for name in selected:
        ask(name, 1)
    if part == 2:
        return
    escalate = set(selected)
    if state["seed"] is not None:
        first = {name: scores.skills(name, [a[:1] for a in tasks], 0) for name, tasks in section.items()}
        if part == 1:
            escalate = {name for name, row in first.items() if not row["passed"]}
        else:
            base = {name: scores.skills(name, tasks, 0) for name, tasks in state["sections"]["1"].items()}
            if scores.mean(first) - scores.mean(base) >= Fraction(-1, 10):
                return
    for name in selected:
        if name in escalate:
            ask(name, 2)
            ask(name, 3)


@contextmanager
def monitoring(state, save):
    stop = threading.Event()
    census = Counter(state.get("census", {}))

    def sample():
        census.update(autonomy.sample())
        state["census"] = dict(census)
        save()

    def watch():
        while not stop.wait(60):
            sample()

    sample()
    thread = threading.Thread(target=watch)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
        sample()


def invoke(argv, calls=None):
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(io.StringIO()):
        try:
            commander.main(argv, gateway=calls)
        except SystemExit as exc:
            raise Stop("Commander stopped. Resume the same attempt.") from exc
    return json.loads(output.getvalue())


def missions(folder, batch, calls, state, save):
    path, work = folder / "missions.jsonl", folder / "commander"
    if state["seed"] is None:
        path = banks.files()[3, "missions"][0]
    elif not path.exists():
        write_bank(path, batch)
    with monitoring(state, save):
        invoke(["run", str(path), str(work)], calls)
    hits = Counter()
    errors = Counter()
    for i, task in enumerate(batch):
        record = read(work / f"{i:03}" / "record.json")
        hits.update(checker.mission(task, record))
        errors.update(s["error"] for s in record["stages"].values() if "error" in s)
    state.update(mission_hits=dict(hits), mission_errors=dict(errors))


def draw(seed):
    seen = banks.exclusions() if seed is not None else None
    batches = {}
    for (part, name), (path, size, _) in banks.files().items():
        batch = banks.rows(path)
        if seed is not None:
            batch = banks.practice(part, name, batch, seed, seen)
            if any(t["split"] != "train" for t in batch) or len(batch) != size:
                raise Stop("Unexpected practice draw.")
        batches[part, name] = batch
    return batches


def estimate(state, parts, rehearsal):
    remaining = 0
    for (part, name), (_, size, _) in banks.files().items():
        if part in parts and part != 3:
            done = state["sections"].get(str(part), {}).get(name, [])
            remaining += size * (1 if part == 2 else 3) - sum(map(len, done))
    seconds = remaining * rehearsal["seconds"] / rehearsal["rows"]
    if 3 in parts and 3 not in state["complete"]:
        seconds += rehearsal["mission_seconds"]
    print(f"Expected GPU hours remaining {seconds/3600:.2f}", flush=True)


def execute(out, parts, *, seed=None, frozen=None, gateway=None):
    out.mkdir(parents=True, exist_ok=True)
    folder = workspace(out)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    checkpoint = folder / "state"
    with (private_root() / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        resume = checkpoint.exists()
        if not resume and any(out.iterdir()):
            raise Stop("No matching checkpoint for existing output.")
        pins = read(frozen) if frozen else banks.freeze()
        if frozen:
            verify(pins)
        state = read(checkpoint) if resume else dict(seed=seed, pins=pins, sections={}, complete=[])
        if state["pins"] != pins or state["seed"] != seed:
            raise Stop("Changed protocol. Resume the original attempt.")
        if seed is None:
            practice = practice_record(pins)
            if not practice.exists() or read(practice)["total"] != 7:
                raise Stop("A full passing rehearsal of this frozen system is required.")
            estimate(state, parts, read(practice))

        def save():
            publish(checkpoint, state)

        save()
        if seed is None:
            reserve(pins, out, resume)
        batches = draw(seed) if parts & {1, 2, 3, 5} else {}
        calls = Calls(folder / "attempts", out / "retries.jsonl", gateway)
        previous = signal.signal(signal.SIGTERM, think_first.terminate)
        try:
            for part in ORDER:
                if part not in parts or part in state["complete"]:
                    continue
                verify(pins)
                print(f"{'REHEARSAL · ' if seed is not None else ''}{TITLES[part-1]}", flush=True)
                if part == 6:
                    state["audit"] = autonomy.audit()
                elif part in (1, 2, 5):
                    sections(state, part, batches, calls, save)
                elif part == 3:
                    missions(folder, batches[3, "missions"], calls, state, save)
                elif part == 4:
                    state["missions"] = invoke(["score", str(folder / "commander"), "--json"])
                elif part == 7:
                    state["loop"] = loop()
                state["complete"].append(part)
                save()
                think_first.release()
            verify(pins)
        finally:
            think_first.release()
            signal.signal(signal.SIGTERM, previous)
        if 4 in state["complete"]:
            shutil.rmtree(folder / "commander", ignore_errors=True)
            (folder / "missions.jsonl").unlink(missing_ok=True)
        shutil.rmtree(folder / "attempts", ignore_errors=True)
        result = report(out, state)
        if seed is not None and result["total"] == 7:
            publish(practice_record(pins), {k: result[k] for k in ("total", "seconds", "rows", "mission_seconds")})
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("freeze", "report", "rehearse", "run"):
        cmd = commands.add_parser(action)
        cmd.add_argument("out", type=Path)
        if action in ("rehearse", "run"):
            cmd.add_argument("--parts", default="1,2,3,4,5,6,7")
        if action == "rehearse":
            cmd.add_argument("--seed", type=int, required=True)
        if action == "run":
            cmd.add_argument("--freeze", type=Path, required=True)
    args = parser.parse_args(argv)
    logging.disable(logging.CRITICAL)
    try:
        if args.action == "freeze":
            pins = banks.freeze()
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x") as stream:
                json.dump(pins, stream, indent=2, sort_keys=True)
                stream.write("\n")
        elif args.action == "report":
            report(args.out)
        else:
            parts = {int(p) for p in args.parts.split(",")}
            if not parts <= set(ORDER):
                raise Stop("Unknown exam part.")
            if parts & {2, 5}:
                parts.add(1)
            if parts & {3, 4}:
                parts.update((3, 4, 6))
            execute(args.out, parts, seed=getattr(args, "seed", None), frozen=getattr(args, "freeze", None))
    except Stop as exc:
        raise SystemExit(str(exc)) from None
    except Exception as exc:
        raise SystemExit(f"Exam stopped ({type(exc).__name__}). Check pins, banks, server and private state.") from None


if __name__ == "__main__":
    main()
