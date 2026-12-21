"""Pending self-build exams are run by selfbuild/run_wo.py, not by CI. A work order's test moves to tests/unit
when its implementation is merged."""

collect_ignore_glob = ["test_wo*.py"]
