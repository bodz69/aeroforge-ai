"""Offline comparisons of complete, protocol-checked real log recordings."""

from collections import Counter

from aeroforge.research.stats import mcnemar_exact

if __package__:
    from . import real_log_review as skill
    from .real_log_columns import original_violations
else:
    import real_log_review as skill
    from real_log_columns import original_violations


def recorded_cells(lines):
    """Index by column and span so one omission doesn't shift the rest of a line."""
    cells = {}
    for line in lines:
        parts = line.split()
        for i, token in enumerate(parts):
            span, sep, value = token.partition(":")
            if sep and value and i + 1 < len(parts):
                cells[parts[0], span] = (token, parts[i + 1])
    return cells


def audit(observations, sheet):
    counts = {name: Counter() for name, _, _ in skill.CHECKS}
    for row, answer, error in observations:
        if error:
            continue  # No recorded sheet. Provider errors still count as misses in paired scores.
        cells = recorded_cells(answer["sheet"]["windows"])
        for start, end, *values in row["input"]:
            for (name, limit, _), value in zip(skill.CHECKS, values, strict=True):
                tally = counts[name]
                tally["cells"] += 1
                token, mark = cells.get((name, f"{start}-{end}"), (None, None))
                if token is None:
                    tally["missing"] += 1
                elif token != sheet.cell(start, end, value, limit):
                    tally["miscopied"] += 1
                elif value is None:
                    tally["missing"] += mark != "missing"
                elif mark not in ("ok", "OVER"):
                    tally["missing"] += 1
                elif value > limit:
                    tally["over_ok"] += mark == "ok"
                else:
                    tally["under_OVER"] += mark == "OVER"
    return counts


def print_audit(observations, sheet):
    counts = audit(observations, sheet)
    print("MARK AUDIT (recorded sheets only, under includes equality)")
    keys = ("cells", "over_ok", "under_OVER", "miscopied", "missing")
    print("column", *keys)
    counts["ALL"] = sum(counts.values(), Counter())
    for name, tally in counts.items():
        print(name, *(tally[key] for key in keys))


def summarize(observations, sheet, repairs, *, audit=False):
    observations = list(observations)
    print("FIRST")
    report(observations)
    if audit and sheet is not skill:
        print_audit(observations, sheet)
    flagged = right = failed = 0
    final = []
    for row, answer, error in observations:
        if not error and (row["task_id"] in repairs if sheet is not skill else original_violations(answer)):
            flagged += 1
            right += skill.grade(row, answer)["pass_strict"]
        if row["task_id"] in repairs:
            revised, failure = repairs[row["task_id"]]
            if failure:
                failed += 1
            else:
                answer = revised
        final.append((row, answer, error))
    print(f"flagged {flagged}: strict right {right}, wrong {flagged - right}")
    if sheet is not skill:
        print(f"AFTER REPAIR ({len(repairs)} attempts, {failed} failed, first retained on failure)")
        report(final)
        if audit:
            print_audit(final, sheet)
    return observations, final


def report(observations):
    counts = {label: [0, 0, 0] for label in [*skill.LABELS, "ALL", "SUBSET"]}
    alarms = clean = 0
    for row, output, error in observations:
        grade = skill.grade(row, output, error)
        ref = row["reference"]
        label = ref["label"]
        for key in [label, "ALL"] + (["SUBSET"] if row["subset"] else []):
            tally = counts[key]
            tally[0] += 1
            tally[1] += grade["pass_relaxed"]
            tally[2] += grade["pass_strict"]
        guess = output or {}
        if label == "NO_FAULT":
            clean += 1
            alarms += int(not error and guess.get("label") in skill.LABELS[:-1])
        if not grade["pass_strict"]:
            print("ERROR", row["task_id"][:12], label, ref["time_s"], "got", guess.get("label"),
                  guess.get("time_s"), grade["errors"][0], flush=True)
    print("label flights correct strict")
    for key, values in counts.items():
        print(key, *values)
    print(f"false alarms {alarms}/{clean}")


def paired(left, right):
    """Pair by flight ID, including failed attempts. Never silently shrink either sample."""
    def scores(records):
        return {row["task_id"]: skill.grade(row, answer, error) for row, answer, error in records}

    a, b = scores(left), scores(right)
    if not a or len(a) != len(left) or len(b) != len(right) or a.keys() != b.keys():
        raise ValueError("Need identical, unique flight IDs for paired recordings")
    for metric in ("pass_strict", "pass_relaxed"):
        wins = {key for key in a if a[key][metric]}
        other = {key for key in b if b[key][metric]}
        only_a, only_b = len(wins - other), len(other - wins)
        print(f"McNemar exact {metric} n={len(a)} first_only={only_a} second_only={only_b} "
              f"p={mcnemar_exact(only_a, only_b):.8g}")
