"""Feedback rounds: think from round 2, and drop a rejected patch that only repeats the same error."""

import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("errors, shows_patch", [
    (["E   assert (2.0 < 1e-10)", "E   assert (2.0 < 1e-10)"], False),
    (["a.py:3: error: Name \"x\" is not defined", "E   assert (2.0 < 1e-10)"], True),
    (["", ""], True),
])
def test_rounds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, errors: list[str], shows_patch: bool) -> None:
    (tmp_path / "WO1.md").write_text("# Order\nDo it.\n## Acceptance\n- passes\n")
    calls: list[list[str]] = []

    def run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        failed = len(calls) <= len(errors)
        out = json.dumps({"verdict": "FAIL" if failed else "PASS", "tests_passed": not failed})
        return subprocess.CompletedProcess(command, int(failed), out, errors[len(calls) - 1] if failed else "")

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(sys, "argv", [
        "run_wo.py", "--wo", "WO1.md", "--test", "t.py", "--python", "py", "--data-dir", str(tmp_path / "data"), "--repo", str(tmp_path),
    ])
    module = runpy.run_path(str(Path(__file__).resolve().parents[2] / "selfbuild/run_wo.py"))
    assert module["main"]() == 0
    assert ["--producer-profile" in c for c in calls] == [False, True, True]
    assert calls[1][-1] == "precise_qwen35_think"
    second, third = ((tmp_path / f"data/WO1.round{i}.md").read_text() for i in (2, 3))
    assert errors[0] in second and "Rejected patch" in second and errors[1] in third
    assert ("Rejected patch" in third) is shows_patch and ("same error" in third) is not shows_patch
