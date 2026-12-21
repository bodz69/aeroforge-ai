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
