#!/usr/bin/env python3
"""Package the tracked working-tree files and write a SHA-256 sidecar."""

import argparse
import fcntl
import hashlib
import os
import re
import stat
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory


def git(*args: str, cwd: Path) -> bytes:
    return subprocess.check_output(("git", *args), cwd=cwd)


def output_directory(root: Path, output: Path) -> Path:
    output = output.resolve()
    git_dirs = {
        Path(os.fsdecode(git("rev-parse", "--path-format=absolute", flag, cwd=root)).rstrip("\n")).resolve()
        for flag in ("--git-dir", "--git-common-dir")
    }
    if output in (root, *root.parents) or any(
        output.is_relative_to(directory) for directory in {root / ".git", *git_dirs}
    ):
        raise ValueError(f"Unsafe package output directory: {output}")
    return output


def package(checkout: Path, output: Path | None = None) -> Path:
    root = Path(os.fsdecode(git("rev-parse", "--show-toplevel", cwd=checkout)).rstrip("\n")).resolve()
    destination = output_directory(root, root / "dist" if output is None else output)
    description = os.fsdecode(git("describe", "--tags", "--always", cwd=root)).strip()
    filename = f"aeroforge-{re.sub(r'[^a-zA-Z0-9._+-]', '-', description)}.tar.gz"
    checksum = f"{filename}.sha256"
    tracked = git("ls-files", "-z", "--cached", cwd=root)
    destination.mkdir(parents=True, exist_ok=True)
    directory = os.open(destination, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        if any(os.path.lexists(destination / name) for name in (filename, checksum)):
            raise FileExistsError(f"Package output already exists: {destination / filename}")
        with TemporaryDirectory(prefix=".package-", dir=destination) as staging:
            archive_path = Path(staging) / filename
            with tarfile.open(archive_path, "w:gz", dereference=False) as archive:
                for item in sorted(set(tracked.split(b"\0")) - {b""}):
                    relative = Path(os.fsdecode(item))
                    source = root / relative
                    if not source.is_relative_to(root) or source.parent.resolve() != source.parent:
                        raise ValueError(f"Unsafe tracked path: {relative}")
                    mode = source.lstat().st_mode
                    if not (stat.S_ISREG(mode) or stat.S_ISLNK(mode)):
                        raise ValueError(f"Unsupported tracked file type: {relative}")
                    archive.add(source, arcname=relative.as_posix(), recursive=False)
            with archive_path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            checksum_path = Path(staging) / checksum
            checksum_path.write_text(f"{digest}  {filename}\n", encoding="ascii")
            for source in (archive_path, checksum_path):
                os.link(source, source.name, dst_dir_fd=directory)
    finally:
        os.close(directory)
    return destination / filename


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, help="Output directory (default: checkout dist/)")
    args = parser.parse_args()
    try:
        print(package(Path(__file__).resolve().parent, args.output_dir))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
