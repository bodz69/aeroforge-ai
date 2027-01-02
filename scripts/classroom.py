"""Resumable MU8 worksheet practice. Only explicit external commands answer prompts."""

import argparse
import fcntl
import json
import secrets
import shlex
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from aeroforge.application.slice import canonical_json, sha256
from aeroforge.domain.model import InvalidStructuredOutput
from aeroforge.skills.registry import MODEL_CONTRACTS, REPO_ROOT, ROLES_V3_DIR, manifest

if __package__:
    from .classroom_sheet import SOLVERS, Rejected, Worksheet
else:
    from classroom_sheet import SOLVERS, Rejected, Worksheet


DOCS = REPO_ROOT / "docs"
PROTOCOL = DOCS / "protocols/classroom_v1.md"
LEDGER = DOCS / "CLASSROOM.md"
PHASES = ("exercise", "pack", "check", "exam", "decide")


def encode(value):
    # Preserve insertion order in messages, schema and worked examples through every resume.
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def digest(value):
    return sha256(encode(value))


def write(path, value):
    pending = path.with_suffix(".tmp")
    pending.write_bytes(encode(value) + b"\n")
    pending.replace(path)


def pins(sheet):
    name = sheet.spec.name
    spec = manifest(name)
    files = [
        Path(__file__), Path(__file__).with_name("classroom_sheet.py"), PROTOCOL,
        REPO_ROOT / "scripts/config_sheet.py", REPO_ROOT / "scripts/work_sheets.py",
        ROLES_V3_DIR / spec.role_path().name, MODEL_CONTRACTS / (sheet.role.output_schema + ".json"),
        MODEL_CONTRACTS / "registry.json", spec.input_schema_path(), REPO_ROOT / f"contracts/skills/{name}.json",
        *[REPO_ROOT / "contracts/core" / file for file in
          ("MANIFEST.json", "params.v2.json", "vehicles/quad_x_2kg.json", "vehicles/hexa_x_8kg.json")],
    ]
    modules = [f"skills/{name}", "skills/configuration", "skills/bank", "skills/base", "skills/registry",
               "skills/sheet_consistency", "skills/telemetry", "core/params", "core/fc/gate", "core/fc/prearm",
               "application/model_schema", "application/role_profiles", "application/commander_rules"]
    files.extend(REPO_ROOT / f"src/aeroforge/{module}.py" for module in modules)
    return {str(p.relative_to(REPO_ROOT)): sha256(p.read_bytes()) for p in files}


def invoke(command, payload):
    if not command:
        raise ValueError("Missing command")
    with TemporaryDirectory() as cwd:
        result = subprocess.run(shlex.split(command), cwd=cwd, input=encode(payload) + b"\n",
                                stdout=subprocess.PIPE, check=True)
    try:
        return json.loads(result.stdout)
    except (UnicodeDecodeError, json.JSONDecodeError):
        # A successful process with unusable output has spent its first answer.
        return None


def paired(sheet, rows, answers):
    counts = Counter()
    for row, old, new in zip(rows, answers["old"], answers["new"], strict=True):
        a, b = sheet.mark(row, old), sheet.mark(row, new)
        counts["old"] += a["strict"]
        counts["new"] += b["strict"]
        counts["wins"] += b["strict"] and not a["strict"]
        counts["losses"] += a["strict"] and not b["strict"]
        counts["added_danger"] += b["danger"] and not a["danger"]
    return dict(n=len(rows), **counts)


def keep(scores):
    return scores["wins"] > scores["losses"] and scores["added_danger"] == 0


def append(entry):
    line = json.dumps(entry, ensure_ascii=False, indent=2)
    heading = f"## {entry['skill']} · {entry['run']} · round {entry['round']}"
    block = f"\n{heading}\n\n```json\n{line}\n```\n"
    with LEDGER.open("a+", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        previous = stream.read()
        if block in previous:  # Interrupted between append and state commit.
            return
        if heading in previous.splitlines():
            raise ValueError("Conflicting ledger entry")
        stream.write(block)


class Classroom:
    def __init__(self, root, args):
        self.root = root
        self.path = root / "state.json"
        self.args = args
        if self.path.exists():
            self.snapshot = sha256(self.path.read_bytes())
            record = json.loads(self.path.read_bytes())
            self.state = record["state"]
            if record["sha256"] != digest(self.state):
                raise ValueError("State digest mismatch")
            self.sheet = Worksheet(self.state["skill"])
            self.verify()
        else:
            if args.command not in ("exercise", "run") or not args.skill or not args.model:
                raise ValueError("Start with exercise or run, --skill and --model")
            if any(p.name != ".lock" for p in root.iterdir()):
                raise ValueError("Expected a new private directory")
            self.sheet = Worksheet(args.skill)
            self.state = dict(run=secrets.token_hex(12), skill=args.skill, model=digest(args.model),
                              rounds=args.rounds or 5, per_family=args.per_family or 6,
                              pins=pins(self.sheet), current=self.sheet.base, seen=[], seeds=[],
                              history=[], stale=0, phase="exercise", draws={}, answers={})
            self.save()
        for key in ("skill", "rounds", "per_family"):
            if getattr(args, key) is not None and getattr(args, key) != self.state[key]:
                raise ValueError(f"Cannot change {key}")
        if args.model and digest(args.model) != self.state["model"]:
            raise ValueError("Model command changed")

    def verify(self):
        if not self.path.is_file() or sha256(self.path.read_bytes()) != self.snapshot:
            # Keep an injected draw out of the next invocation too, even if the
            # command recomputed the checksum of its replacement checkpoint.
            self.save()
            raise ValueError("Protected state changed")
        if pins(self.sheet) != self.state["pins"]:
            raise ValueError("Protected source changed")

    def save(self):
        write(self.path, dict(state=self.state, sha256=digest(self.state)))
        self.snapshot = sha256(self.path.read_bytes())

    def draw(self, phase):
        """Reserve each seed before generation. Replaying a partial draw never resamples it."""
        s, spec = self.state, self.sheet.spec
        draw = s["draws"].setdefault(phase, dict(seeds=[], rows=[]))
        if "sha256" in draw:
            if digest(draw["rows"]) != draw["sha256"]:
                raise ValueError("Draw changed")
            return draw["rows"]
        families = spec.families
        total = 300 if phase == "proof" else len(families) * s["per_family"]
        size, extra = divmod(total, len(families))
        need = {f: size + (i < extra) for i, f in enumerate(families)}
        seen = set(s["seen"])
        rows = []
        for attempt in range(100):
            if attempt == len(draw["seeds"]):
                seed = secrets.randbits(63)
                if seed in s["seeds"]:
                    raise ValueError("Seed reuse")
                s["seeds"].append(seed)
                draw["seeds"].append(seed)
                self.save()
            for row in spec.generate("dev", draw["seeds"][attempt], max(need.values())):
                if row["split"] != "dev" or row["skill"] != spec.name:
                    raise ValueError("Expected matching development rows")
                key = sha256(canonical_json(row["input"]))
                if key not in seen and need[row["family"]] > 0:
                    seen.add(key)
                    need[row["family"]] -= 1
                    rows.append(row)
            if not any(need.values()):
                break
        else:
            raise ValueError("Insufficient fresh rows")
        s["seen"] = sorted(seen)
        draw.update(rows=rows, sha256=digest(rows))
        self.save()
        return rows

    def observe(self, phase, configs):
        s = self.state
        rows = self.draw(phase)
        prompts = {arm: self.sheet.render(config) for arm, config in configs.items()}
        answers = s["answers"].setdefault(phase, {arm: [] for arm in prompts})
        # Preflight the entire pair before spending a single observation.
        for prompt in prompts.values():
            for row in rows:
                self.sheet.request(prompt, row)
        for i, row in enumerate(rows):
            for arm in reversed(prompts) if i % 2 else prompts:
                if i < len(answers[arm]):
                    continue
                request, _ = self.sheet.request(prompts[arm], row)
                try:
                    answer = invoke(self.args.model, request)
                finally:
                    self.verify()
                answers[arm].append(answer)
                self.save()

    def exercise(self):
        self.observe("exercise", dict(old=self.state["current"]))

    def pack(self):
        s = self.state
        path = DOCS / "methods" / (s["skill"] + ".md")
        notes = dict(source=f"docs/methods/{path.name}", text=path.read_text()) if path.is_file() else None
        pack = self.sheet.pack(s["draws"]["exercise"]["rows"], s["answers"]["exercise"]["old"],
                               s["current"], notes)
        pack.update(run=s["run"], round=len(s["history"]) + 1, protected=digest(s["pins"]))
        s["exercise_score"] = dict(n=pack["n"], strict=pack["n"] - len(pack["misses"]))
        s["pack"] = digest(pack)
        write(self.root / "pack.json", pack)

    def check(self):
        s = self.state
        pack = json.loads((self.root / "pack.json").read_bytes())
        if digest(pack) != s["pack"]:
            raise ValueError("Lesson pack changed")
        if "proposal" not in s:
            if self.args.teacher:
                try:
                    result = invoke(self.args.teacher, pack)
                finally:
                    self.verify()
            else:
                reply = json.loads((self.root / "reply.json").read_bytes())
                if reply["pack"] != s["pack"]:
                    raise ValueError("Teacher reply for a different pack")
                result = reply["proposal"]
            s["proposal"] = result
            self.save()
        try:
            candidate = self.sheet.proposal(s["proposal"], s["current"])
            s["change"] = s["proposal"]["change"]
            prompt = self.sheet.render(candidate)
            self.sheet.request(prompt, s["draws"]["exercise"]["rows"][0])
            largest = 0
            for row in self.draw("proof"):
                self.sheet.solve(row, candidate)
                _, estimate = self.sheet.request(prompt, row)
                largest = max(largest, estimate)
            s.update(candidate=candidate, largest=largest)
        except (Rejected, InvalidStructuredOutput) as exc:
            s["rejection"] = str(exc) if isinstance(exc, Rejected) else "invalid solved sheet"
        # Only the proof digest and input exclusions need to survive this stage.
        if "proof" in s["draws"]:
            del s["draws"]["proof"]["rows"]

    def exam(self):
        try:
            self.observe("exam", dict(old=self.state["current"], new=self.state["candidate"]))
        except Rejected as exc:
            self.state["rejection"] = str(exc)

    def decide(self):
        s = self.state
        scores = None
        if "rejection" not in s:
            scores = paired(self.sheet, self.draw("exam"), s["answers"]["exam"])
        kept = bool(scores and keep(scores))
        entry = dict(run=s["run"], skill=s["skill"], round=len(s["history"]) + 1,
                     draws={k: dict(seeds=v["seeds"], sha256=v["sha256"]) for k, v in s["draws"].items()},
                     protected=digest(s["pins"]), protocol=s["pins"]["docs/protocols/classroom_v1.md"],
                     model=s["model"], pack=s["pack"], proposal=digest(s["proposal"]),
                     old=sha256(self.sheet.render(s["current"]).encode()),
                     new=sha256(self.sheet.render(s["candidate"]).encode()) if "candidate" in s else None,
                     answers=digest(s["answers"]), exercise=s["exercise_score"], scores=scores,
                     decision="KEEP" if kept else "REVERT", change=s.get("change", "Rejected proposal"),
                     reason=s.get("rejection"))
        self.verify()
        append(entry)
        write(self.root / f"round-{entry['round']}.json", {k: v for k, v in s.items() if k != "history"})
        if kept:
            s["current"] = s["candidate"]
        s["history"].append(entry)
        s["stale"] = 0 if kept else s["stale"] + 1
        s.update(draws={}, answers={})
        for key in ("pack", "exercise_score", "proposal", "change", "candidate", "largest", "rejection"):
            s.pop(key, None)
        write(self.root / "current.json", s["current"])
        (self.root / "current.txt").write_text(self.sheet.render(s["current"]), encoding="utf-8")
        print(encode(entry).decode())

    def step(self, phase):
        s = self.state
        if phase != s["phase"]:
            raise ValueError(f"Expected {s['phase']}")
        getattr(self, phase)()
        self.verify()
        if phase == "decide":
            s["phase"] = "done" if s["stale"] >= 2 or len(s["history"]) >= s["rounds"] else "exercise"
        else:
            s["phase"] = "decide" if "rejection" in s else PHASES[PHASES.index(phase) + 1]
        self.save()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=(*PHASES, "teach", "run"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--skill", choices=SOLVERS)
    parser.add_argument("--model")
    parser.add_argument("--teacher")
    parser.add_argument("--rounds", type=int)
    parser.add_argument("--per-family", type=int)
    args = parser.parse_args(argv)
    if any(x is not None and x < 1 for x in (args.rounds, args.per_family)):
        parser.error("Counts must be positive")
    if args.command in ("exercise", "exam", "run") and not args.model:
        parser.error("Supply --model")
    if args.command in ("teach", "run") and not args.teacher:
        parser.error("Supply --teacher")
    root = args.root.resolve()
    if args.command == "teach":
        pack = json.loads((root / "pack.json").read_bytes())
        if pack["skill"] not in SOLVERS:
            raise ValueError("Unexpected skill")
        sheet = Worksheet(pack["skill"])
        if digest(pins(sheet)) != pack["protected"]:
            raise ValueError("Different classroom checkout")
        result = invoke(args.teacher, pack)
        if digest(pins(sheet)) != pack["protected"]:
            raise ValueError("Protected source changed")
        write(root / "reply.json", dict(pack=digest(pack), proposal=result))
        return
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        room = Classroom(root, args)
        if args.command == "run":
            while room.state["phase"] != "done":
                room.step(room.state["phase"])
        else:
            room.step(args.command)
        print("Next:", room.state["phase"], room.state.get("rejection", ""))


if __name__ == "__main__":
    main()
