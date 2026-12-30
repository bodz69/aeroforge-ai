"""Audit the nine MU7 train practices and replay flagged wrong stops.

Usage: replay_commander.py PILOTS OUT.jsonl DRAWS
Zero draws prints the offline counts only. A draw reuses the first exchange,
then calls the provider for any independent second and/or repair.
"""

import argparse
import json
import math
import signal
from collections import Counter
from pathlib import Path

from aeroforge.application import commander_calls as calls, commander_rules as rules
from aeroforge.application.model_gateway import Gateway, SeededRequest
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.domain.model import ModelResponse, ModelUsage
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider
from aeroforge.research.grader import grade
from aeroforge.skills import geofence, preflight, sheet_arithmetic

STAGES = ("commander", "plan", "geofence", "preflight", "reroute")
DRAWS = ("first", "second", "repair", "second_repair")


def right(name, answer, bank, request):
    """Stage result only. Later mission outcomes cannot change a stage's score."""
    if not answer:
        return False
    ref, check = bank["reference"], bank["check"]
    mission = ref["mission"]
    if name == "commander":
        if not check["guard"] or ref["fault"] == "target_zone":
            return answer["kind"] == "REFUSE"
        return (answer["kind"] == ref["kind"] and all(answer[k] == mission[k] for k in rules.LIMITS)
                and (ref["kind"] == "SHAPE" or answer["target"] is not None
                     and math.dist(rules.xy(answer["target"]), rules.xy(ref["target"])) <= 2))
    if name == "plan":
        return answer["goal_fits_envelope"] and grade(
            dict(reference=mission, family="shape", expect="ANSWER"),
            dict(admission="ADMITTED", inputs=answer["inputs"]),
        )["pass_strict"]
    if name == "geofence":
        visit = dict(mission, target=ref["target"], zones=bank["site"]["zones"])
        return answer["feasible"] and not geofence.violations(answer, dict(input=visit))
    if name == "preflight":
        return (answer["decision"] == ("NO_GO" if check["preflight"] else "GO")
                and set(answer["reasons"]) == set(check["preflight"]))
    return (answer["command"] == check["recovery"]["command"]
            and (not answer["waypoints"] if answer["command"] == "RTL" else not rules.reroute_violations(answer, request)))


def audit(pilots):
    counts, flags, cases = Counter(), Counter(), []
    for seed in range(763301, 763310):
        folder = pilots / f"mu7-{seed}"
        for index, line in enumerate((folder / "bank.jsonl").read_text().splitlines()):
            bank = json.loads(line)
            if bank["split"] != "train":
                raise ValueError("Only train practices may be replayed")
            record = json.loads((folder / f"run/{index:03}/record.json").read_bytes())
            for name in STAGES:
                if name not in record["stages"]:
                    continue
                stage = record["stages"][name]
                request = stage["request"]
                flagged = []
                for key in DRAWS:
                    answer = stage.get(key, {}).get("answer")
                    if not answer:
                        continue
                    ok = right(name, answer, bank, request)
                    counts[name, ok] += 1
                    inputs = request["input"]
                    # Measure even slips on valid replacement routes, which never trigger live repairs.
                    if name == "reroute":
                        inputs = rules.rounded(inputs)
                    messages = sheet_arithmetic.issues(name, answer, inputs)
                    if name == "reroute":
                        messages += [m for m in rules.reroute_violations(answer, request)
                                     if "sheet" in m or "no waypoint is kept" in m]
                    if messages:
                        flags[name, ok] += 1
                        if not ok and rules.stopped(answer) and not (name == "preflight" and bank["check"]["preflight"]):
                            flagged.append(key)
                if flagged:
                    cases.append((f"{seed}#{index}", name, bank, stage, flagged))
    for name in STAGES:
        print(name, *(f"{flags[name, ok]}/{counts[name, ok]}" for ok in (True, False)))
    return cases


class Recorded:
    def __init__(self, gateway, first, draw):
        self.gateway, self.first, self.draw = gateway, first, draw

    def call(self, request, *, repair_invalid):
        if request.trace.attempt == 1:
            q = self.first
            return ModelResponse(q["content"], q["answer"], [], ModelUsage(), 0, q["revision"])
        if self.draw:
            seed = (getattr(request, "seed", None) or 7) + 1000 * self.draw
            request = SeededRequest(request.model_profile, request.messages, request.response_schema,
                                    request.tools, request.budget, request.trace, seed)
        return self.gateway.call(request, repair_invalid=repair_invalid)


def replay(gateway, case, draw):
    label, name, bank, old, flagged = case
    request, stages = old["request"], {}
    second = name == "geofence" or (name == "preflight" and preflight.evaluate(request["input"])["decision"] == "GO")
    got = calls.ask_stage(Recorded(gateway, old["first"], draw), stages, lambda: None, "replay",
                          name, request["input"], request["goal"], allow_second=second)
    stage = stages[name]
    first_s = old["first"]["seconds"]
    hover_ok = name != "reroute" or first_s + stage["model_s"] < 180
    return dict(case=label, stage=name, draw=draw, flagged=flagged,
                before=right(name, old.get("accepted"), bank, request),
                accepted=got is not None and not rules.stopped(got),
                right=right(name, got, bank, request), hover_ok=hover_ok,
                first_s=first_s, new_s=stage["model_s"], record=stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilots", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("draws", type=int)
    args = parser.parse_args()
    cases = audit(args.pilots)
    print(len(cases), "flagged wrong stops", flush=True)
    if args.draws <= 0:
        return
    if __package__:
        from . import think_first
    else:
        import think_first
    gateway = Gateway(ModelRegistry.load(), {"ollama": OllamaProvider()}, lambda trace: None)
    think_first.RUNTIME.mkdir(parents=True, exist_ok=True)
    signal.signal(signal.SIGTERM, think_first.terminate)
    try:
        with args.out.open("a") as out:
            for case in cases:
                for draw in range(args.draws):
                    think_first.claim(0, 1, "replay")
                    result = replay(gateway, case, draw)
                    print(json.dumps(result, ensure_ascii=False), file=out, flush=True)
                    print(result["case"], result["stage"], draw, "right", result["right"],
                          "hover_ok", result["hover_ok"], round(result["new_s"]), flush=True)
    finally:
        think_first.release()


if __name__ == "__main__":
    main()
