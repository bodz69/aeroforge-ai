"""C01: Evidence packaging is incomplete."""

import hashlib
import runpy
import subprocess
import tarfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "package.py"


def test_evidence_packaging(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "tracked.txt").write_text("evidence")
    (repo / "private.txt").write_text("untracked")
    subprocess.run(["git", "add", "tracked.txt"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "commit", "-qm", "packaging fixture"],
        cwd=repo, check=True,
    )
    package = runpy.run_path(str(SCRIPT))["package"]
    alias = tmp_path / "repo-alias"
    alias.symlink_to(repo, target_is_directory=True)
    for unsafe in (repo, tmp_path, repo / ".git" / "artifacts", alias):
        with pytest.raises(ValueError, match="Unsafe package output"):
            package(repo, unsafe)
    output = repo / "dist"
    output.mkdir()
    sentinel = output / "keep.txt"
    sentinel.write_text("keep")
    artifact = package(repo)
    with tarfile.open(artifact) as archive:
        assert archive.getnames() == ["tracked.txt"]
        assert archive.extractfile("tracked.txt").read() == b"evidence"
    checksum = artifact.with_suffix(".gz.sha256")
    assert checksum.read_text() == f"{hashlib.sha256(artifact.read_bytes()).hexdigest()}  {artifact.name}\n"
    with pytest.raises(FileExistsError):
        package(repo)
    assert sentinel.read_text() == "keep"
    assert (repo / "private.txt").read_text() == "untracked"
    assert not list(output.glob(".package-*"))
