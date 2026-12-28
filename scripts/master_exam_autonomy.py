"""Offline import and provenance audit, plus the live MU7 process census."""

import ast
import json
import os
import re
import shutil
import subprocess
from collections import deque
from importlib.util import resolve_name
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRIES = ("scripts.commander", "aeroforge.core_runner_v3.__main__",
           "aeroforge.verification.uav_verifier_v3", "aeroforge.workers.runner",
           "aeroforge.workers.uav", "aeroforge.workers.uav_experiments")
IMAGE = re.compile(r"(?i)(?:\bpx4io/|\bpx4[-_/][\w.-]+[:@/]|\bpx4-sitl|\bpx4[:@])")
BANNED = re.compile(r"(?i)\b(?:mavsdk|aeroforge\.uav_runner|px4)(?![a-z0-9])")


def dependencies(path, name):
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            yield base
            yield from (base + "." + a.name for a in node.names if a.name != "*")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if IMAGE.search(node.value):
                yield "PX4 image"
            if node.value.startswith(("aeroforge.uav_runner", "mavsdk")):
                yield node.value.split(":")[0]
        elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            if getattr(node.func, "id", getattr(node.func, "attr", "")) in ("import_module", "__import__"):
                if isinstance(node.args[0].value, str):
                    yield node.args[0].value


def imports(root=ROOT, entries=ENTRIES):
    findings = []
    handler = os.getenv("AEROFORGE_WORKER_HANDLER", "").partition(":")[0]
    for entry in (*entries, *((handler,) if handler else ())):
        seen = set()
        pending = deque([(entry,)])
        while pending:
            chain = pending.popleft()
            name = chain[-1]
            if name in seen:
                continue
            seen.add(name)
            if name == "PX4 image" or re.match(r"^(mavsdk|aeroforge\.uav_runner)(\.|$)", name):
                findings.append(" -> ".join(chain))
                continue
            if not all(p.isidentifier() for p in name.split(".")):
                continue
            module = Path(*name.split("."))
            paths = (base / file for base in (root / "src", root)
                     for file in (module.with_suffix(".py"), module / "__init__.py"))
            path = next((p for p in paths if p.is_file()), None)
            if path is None:
                if name == entry:
                    findings.append("Missing entry " + name)
                continue
            for dep in dependencies(path, name):
                pending.append((*chain, dep))
            if "." in name:
                pending.append((*chain, name.rpartition(".")[0]))
    return findings


def authorship(root=ROOT):
    accepted = set()
    for line in (root / "selfbuild/LEDGER.md").read_text().splitlines():
        cells = [s.strip() for s in line.strip("|").split("|")]
        if len(cells) >= 7 and cells[5:7] == ["accepted", "yes"]:
            if order := re.match(r"WO\d+[a-z0-9]*\b", cells[1]):
                accepted.add(order[0])
    history = subprocess.check_output(
        ["git", "log", "--full-history", "--simplify-merges", "--format=%H %s", "--", "src/aeroforge/core/fc"],
        cwd=root, text=True).splitlines()
    unmatched = []
    for line in history:
        commit, subject = line.split(" ", 1)
        if commit.startswith("430846b"):
            continue
        orders = re.findall(r"\bWO\d+[a-z0-9]*\b", subject)
        if not orders or not set(orders) <= accepted:
            unmatched.append(commit)
    if not history or subprocess.check_output(["git", "rev-parse", "--is-shallow-repository"],
                                              cwd=root, text=True).strip() != "false":
        unmatched.append("incomplete history")
    return dict(commits=len(history), unmatched=unmatched)


def audit():
    return dict(imports=imports(), **authorship())


def sample():
    """Retain only counts. A failed inspection cannot certify a clean interval."""
    hits = errors = 0
    uid = os.getuid()
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if proc.stat().st_uid == uid:
                args = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
                hits += bool(BANNED.search(args) or IMAGE.search(args))
        except (FileNotFoundError, ProcessLookupError):
            continue
        except OSError:
            errors += 1
    for engine in ("docker", "podman"):
        if not shutil.which(engine):
            continue
        try:
            listing = subprocess.check_output([engine, "ps", "--format", "{{.ID}} {{.Image}} {{.Names}}"],
                                              timeout=8, stderr=subprocess.DEVNULL, text=True)
            for line in listing.splitlines():
                if BANNED.search(line) or IMAGE.search(line):
                    pid = subprocess.check_output([engine, "inspect", "-f", "{{.State.Pid}}", line.split()[0]],
                                                  timeout=8, stderr=subprocess.DEVNULL, text=True).strip()
                    hits += (Path("/proc") / pid).stat().st_uid == uid
        except (subprocess.SubprocessError, OSError):
            errors += 1
    return dict(samples=1, forbidden=hits, inspection_errors=errors)


if __name__ == "__main__":
    result = audit()
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result["imports"] or result["unmatched"])))
