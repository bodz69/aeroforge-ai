import subprocess
import sys
from pathlib import Path

from evals.runners import property_eval

from aeroforge.verification.properties import Property

_EVALS = Path(__file__).resolve().parents[2] / "evals"
_SEED_CASES = _EVALS / "dev" / "review_blind_seed.jsonl"


def test_property_eval_on_blind_seed_cases():
    proc = subprocess.run(
        [sys.executable, str(_EVALS / "runners" / "property_eval.py"), "--cases", str(_SEED_CASES)],
        capture_output=True, text=True, check=True, timeout=10,
    )
    caught, false_fail, escapes, runtime = proc.stdout.splitlines()
    assert caught == "Defects caught: 3/3"
    assert false_fail == "Clean falsely failed: 0/3"
    assert escapes == "Escaped defect IDs: none"
    assert runtime.startswith("Runtime: ")


def test_property_eval_reports_escaped_case_ids(monkeypatch):
    monkeypatch.setattr(property_eval, "clamp_suite", lambda _: [Property("passes", lambda: True, ())])
    metrics = property_eval.evaluate(_SEED_CASES, examples=1)

    assert metrics.escaped == ("clamp-01", "clamp-03", "clamp-06")
    assert metrics.caught == 0
    assert metrics.false_fail == 0
    assert metrics.runtime_s >= 0
