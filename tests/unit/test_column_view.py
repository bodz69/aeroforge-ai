"""The model reads a log column by column. The view must hold exactly the rows of the table."""

import csv
import json
from dataclasses import replace
from io import StringIO
from types import SimpleNamespace

from aeroforge.skills.base import ask
from aeroforge.skills.registry import get, role_for
from aeroforge.skills.telemetry import by_column, column_view



def table(view):
    """Read a view back into rows."""
    title, *lines = view.splitlines()
    rows = {}
    for line in lines:
        name, entries = line.split(": ", 1)
        for entry in entries.split(" "):
            span, value = entry.split(":", 1)
            first, _, last = span.partition("-")
            for t in range(int(first), int(last or first) + 1):
                rows.setdefault(t, {})[name] = value
    return title, rows


def test_view_keeps_every_row_of_every_exercise():
    for task in get("diagnose").generate("train", 4711, per_family=4):
        text = task["input"]["telemetry_csv"]
        rows = list(csv.DictReader(StringIO(text)))
        title, view = table(by_column("log", text))
        assert title == f"log, {len(rows)} rows, one every 1 s:"
        assert list(view) and view == {
            int(r["t_s"]): {
                **{k: v for k, v in r.items() if k != "t_s"},
                "position": f"N={r['north_m']},E={r['east_m']}",
            } for r in rows
        }


def test_runs_stop_at_gaps_and_blanks_stay_visible():
    text = "t_s,north_m,east_m,sats\n0,0,0,12\n2,0,0,12\n4,0,-1.5,\n8,0,-1.5,\n10,0,-1.5,4\n"
    assert by_column("x.csv", text) == (
        "x.csv, 5 rows, one every 2 s:\n"
        "north_m: 0-4:0 8-10:0\n"
        "east_m: 0-2:0 4:-1.5 8-10:-1.5\n"
        "sats: 0-2:12 4:unknown 8:unknown 10:4\n"
        "position: 0-2:N=0,E=0 4:N=0,E=-1.5 8-10:N=0,E=-1.5"
    )
    assert by_column("one", "t_s,sats\n3,9\n") == "one, 1 rows, one every 1 s:\nsats: 3:9"


def test_only_roles_that_ask_for_it_get_the_view():
    task = get("diagnose").generate("train", 4712, per_family=1)[0]
    message = get("diagnose").user_message(task)
    sent = []

    def call(request, **_):
        sent.append(request.messages[1]["content"])
        return SimpleNamespace(parsed={})

    role = role_for("diagnose", answer_format="v1")
    for view in (None, "columns"):
        ask(SimpleNamespace(call=call), replace(role, view=view), message, "p", "t")
    assert sent == [message, column_view(message)]
    first, rest = sent[1].split("\n", 1)
    assert json.loads(first) == {"goal": task["goal"], "input": {"mission": task["input"]["mission"]}}
    assert rest == by_column("telemetry", task["input"]["telemetry_csv"])
    log = json.dumps({"goal": "g", "input": {"vehicle_log.csv": "t_s,sats\n0,9\n1,9\n", "commands.csv": "second,command\n"}})
    assert column_view(log) == (
        '{"goal": "g", "input": {"commands.csv": "second,command\\n"}}\n'
        "vehicle_log, 2 rows, one every 1 s:\nsats: 0-1:9"
    )
    # Nothing to turn around: the message stays the same JSON object.
    plain = get("geofence").user_message(get("geofence").generate("train", 1, per_family=1)[0])
    assert json.loads(column_view(plain)) == json.loads(plain)
