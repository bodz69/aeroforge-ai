"""All checks must run, and any single failure must reject a candidate."""

import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("failure", [None, "exam", "ruff", "mypy"])
def test_exam_exit_status(tmp_path: Path, failure: str | None) -> None:
    wrapper = Path(__file__).resolve().parents[2] / "selfbuild/exam.py"
    for name in ("exam", "ruff", "mypy"):
        script = tmp_path / name
        script.write_text(
            f"#!{sys.executable}\nimport sys\nprint('{name}', *sys.argv[1:])\n"
            f"raise SystemExit({int(name == failure)})\n"
        )
        script.chmod(0o755)
    result = subprocess.run(
        [sys.executable, "-I", str(wrapper), str(tmp_path / "exam"),
         "--tools-bin", str(tmp_path), "--lint", "one.py", "two files.py"],
        capture_output=True, text=True,
    )
    assert result.returncode == int(failure is not None), result.stderr
    assert result.stdout.splitlines() == [
        "exam", "ruff check one.py two files.py", "mypy --strict one.py two files.py",
    ]


def test_failed_exam_shows_values(tmp_path: Path) -> None:
    wrapper = Path(__file__).resolve().parents[2] / "selfbuild/exam.py"
    for name in ("python3", "ruff", "mypy"):
        (tmp_path / name).write_text(f'#!/bin/sh\n[ {name} != python3 ] || exec {sys.executable} "$@"\n')
        (tmp_path / name).chmod(0o755)
    exam = tmp_path / "test_x.py"
    exam.write_text("def test_x():\n    seq = 41\n    assert dict(seq=seq) == {'seq': 7}\n\n\nif __name__ == '__main__':\n    test_x()\n")
    result = subprocess.run(
        [sys.executable, "-I", str(wrapper), exam.name, "--tools-bin", str(tmp_path), "--lint", "one.py"],
        capture_output=True, text=True, cwd=tmp_path,
    )
    assert result.returncode == 1
    assert "{'seq': 41} != {'seq': 7}" in result.stdout, result.stdout + result.stderr
