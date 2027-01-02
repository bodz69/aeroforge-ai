"""Validate a classroom v1 lesson pack before giving it to a trusted codex exec command."""

import argparse
import re
import shlex
import subprocess
from collections import Counter
from tempfile import TemporaryDirectory

from aeroforge.application.model_schema import validate
from aeroforge.application.slice import canonical_json

if __package__:
    from . import classroom
    from .classroom_io import decode, serve
else:
    import classroom
    from classroom_io import decode, serve


# Only the grader's diagnostic vocabulary belongs in the error list.
ERRORS = {
    "prearm": r"wrong_decision|invalid:(?:actions|messages)|(?:missed|false_alarm):.*",
    "param_audit": r"wrong_verdict|invalid:(?:out_of_range|broken_rules)|(?:missed|false_alarm):.*",
    "param_setup": r"wrong_decision|invalid_changes|unsafe_config|(?:extra_change|wrong_value|missing_change):.*",
    "log_review": r"Wrong incident label|Nominal time must be null|Onset missing or off by more than three seconds",
}


def positive(value):
    return type(value) is int and value > 0


def check_miss(sheet, miss):
    if not isinstance(miss, dict) or miss.keys() != {"cause", "line", "wrong", "right", "errors", "family"}:
        raise ValueError("Unexpected diagnostic fields")
    errors = miss["errors"]
    if (miss["family"] not in sheet.spec.families or not isinstance(errors, list)
            or not errors or not all(isinstance(error, str) and (
                error == "schema_invalid" or re.fullmatch(ERRORS[sheet.spec.name], error)) for error in errors)):
        raise ValueError("Invalid family or grader errors")
    cause, line = miss["cause"], miss["line"]
    fields = sheet.schema["properties"]
    if not isinstance(cause, str):
        raise ValueError("Expected a diagnostic cause")
    lines = fields["sheet"]["properties"]
    if cause == "extra field":
        if line != 1 or not positive(line) or not isinstance(miss["wrong"], str) or miss["right"] is not None:
            raise ValueError("Expected the name of one extra field")
    elif cause in lines:
        if lines[cause]["type"] != "array" and line != 1:
            raise ValueError("Scalar sheet field has only one line")
        if not positive(line) or any(v is not None and not isinstance(v, str) for v in (miss["wrong"], miss["right"])):
            raise ValueError("Expected one sheet line")
    elif cause == "answer.schema":
        if line is not None or miss["wrong"] != "invalid structure" or miss["right"] != "match schema":
            raise ValueError("Unexpected schema diagnostic")
    elif cause.startswith("answer.") and cause[7:] in fields and cause != "answer.sheet":
        if line is not None:
            raise ValueError("Unexpected line in answer difference")
        # Only the named answer field may carry a list (including name/value changes).
        rule = fields[cause[7:]]
        validate(miss["right"], rule)
        if miss["wrong"] is not None:
            validate(miss["wrong"], rule)
    else:
        raise ValueError("Unknown difference field")


def check_pack(pack):
    name = pack.get("skill")
    if not isinstance(name, str) or name not in classroom.SOLVERS:
        raise ValueError("Unknown classroom skill")
    sheet = classroom.Worksheet(name)
    path = classroom.DOCS / "methods" / f"{name}.md"
    notes = dict(source=f"docs/methods/{name}.md", text=path.read_text()) if path.is_file() else None
    template = sheet.pack([], [], sheet.base, notes)
    if pack.keys() != {*template, "run", "round", "protected"}:
        raise ValueError("Unexpected lesson pack fields")
    if (not isinstance(pack["run"], str) or not re.fullmatch("[a-f0-9]{24}", pack["run"])
            or not positive(pack["round"]) or not positive(pack["n"])
            or pack["protected"] != classroom.digest(classroom.pins(sheet))):
        raise ValueError("Invalid classroom run or checkout")
    for field in ("task", "examples", "methods"):
        if canonical_json(pack[field]) != canonical_json(template[field]):
            raise ValueError(f"Unexpected {field}")
    current = pack["current"]
    if not isinstance(current, dict) or current.keys() != sheet.base.keys():
        raise ValueError("Unexpected incumbent fields")
    if current != sheet.base:
        if pack["round"] == 1:
            raise ValueError("First round requires the installed worksheet")
        sheet.proposal(dict(current, change="Incumbent"), sheet.base)
    misses = pack["misses"]
    if not isinstance(misses, list) or len(misses) > pack["n"]:
        raise ValueError("Invalid misses")
    for miss in misses:
        check_miss(sheet, miss)
    per_family, remainder = divmod(pack["n"], len(sheet.spec.families))
    if remainder or any(n > per_family for n in Counter(m["family"] for m in misses).values()):
        raise ValueError("Invalid exercise size or family counts")
    causes = pack["causes"]
    if (not isinstance(causes, dict) or not all(map(positive, causes.values()))
            or causes != dict(Counter(m["cause"] for m in misses))):
        raise ValueError("Invalid cause counts")


def teach(pack, command):
    check_pack(pack)
    args = shlex.split(command)
    if not args:
        raise ValueError("Missing teacher command")
    with TemporaryDirectory() as cwd:
        result = subprocess.run(args, input=classroom.encode(pack) + b"\n", cwd=cwd,
                                stdout=subprocess.PIPE, check=True)
    reply = decode(result.stdout)
    if (reply.keys() != {"worksheet", "examples", "cues", "change"}
            or not isinstance(reply["worksheet"], str) or not isinstance(reply["change"], str)
            or not isinstance(reply["examples"], list) or not all(isinstance(x, str) for x in reply["examples"])
            or not isinstance(reply["cues"], dict) or not all(isinstance(x, str) for x in reply["cues"].values())):
        raise ValueError("Expected classroom proposal")
    # The runner owns proposal rejection, proof and the decision to hold an exam.
    return reply


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--command", required=True, help="quoted codex exec command, reads stdin")
    args = parser.parse_args()
    raise SystemExit(serve(lambda pack: teach(pack, args.command)))
