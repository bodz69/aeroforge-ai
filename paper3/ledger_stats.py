"""Count recorded submissions, not model calls. Read only the ledger and order names."""
from collections import defaultdict
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / "selfbuild"
ID = re.compile(r"WO(\d+)[a-z0-9]*")


def orders():
    phases = {ID.match(p.stem)[0]: p.parent.name for p in ROOT.glob("K*/WO*.md")}
    records = defaultdict(list)
    for line in (ROOT / "LEDGER.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("| 20"):
            continue
        _, _, label, attempt, exam, review, decision, merged, note = map(str.strip, line.split("|", 8))
        match = ID.match(label)
        if not match:
            continue
        key = match[0]
        assert key in phases and merged in ("yes", "no")
        assert (merged == "yes") == (decision == "accepted")
        if merged == "yes":
            assert exam == "PASS" and review == "APPROVE"
        records[key].append((int(attempt.split()[0]), exam, review, decision, merged, bool(re.search(r"\bsplit\b", note, re.I))))
    assert set(phases) - records.keys() == {"WO25c2"}  # unattempted design
    return records, phases


def statistics():
    records, phases = orders()
    groups = {p: [] for p in ("K2", "K3", "K4", "Total", "WO24–26", "WO27", "WO28", "WO29")}
    for key in records:
        groups[phases[key]].append(key)
        groups["Total"].append(key)
        if phases[key] == "K4":
            number = int(ID.fullmatch(key)[1])
            groups["WO24–26" if number <= 26 else f"WO{number}"].append(key)
    result = {}
    for phase, keys in groups.items():
        rows = [row for k in keys for row in records[k]]
        accepted = {k for k in keys if records[k][-1][4] == "yes"}
        assert len(accepted) == sum(r[4] == "yes" for r in rows)
        result[phase] = dict(
            orders=len(keys), accepted=len(accepted),
            first=sum(records[k][0][4] == "yes" for k in keys),
            rounds=len(rows), split=sum(any(r[5] for r in records[k]) for k in keys),
            first_exam=sum(records[k][0][1] == "PASS" for k in keys),
            never_merged=len(keys) - len(accepted),
            withheld=sum(r[3] == "withheld" for r in rows),
            unmerged=sum(r[4] == "no" for r in rows),
            approved_held=sum(r[1:3] == ("PASS", "APPROVE") and r[4] == "no" for r in rows),
            exam_held=sum(r[1] == "PASS" and r[4] == "no" for r in rows),
        )
    return result


if __name__ == "__main__":
    stats = statistics()
    print("phase", *stats["Total"], sep="\t")
    for name, counts in stats.items():
        print(name, *counts.values(), sep="\t")
