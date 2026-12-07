#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
    printf 'Usage: %s TARGET_DIR\n' "$0" >&2
    exit 2
fi

source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../examples/code_change/clamp_repo" && pwd)"
target=$1
mkdir -p -- "$target"
shopt -s nullglob dotglob
entries=("$target"/*)
if (( ${#entries[@]} )); then
    printf 'Target directory must be empty: %s\n' "$target" >&2
    exit 1
fi

mkdir -- "$target/tests"
cp -- "$source_dir/clamp.py" "$source_dir/requirement.md" "$target/"
cp -- "$source_dir/tests/test_clamp.py" "$target/tests/"
git -C "$target" init --quiet --template=
git -C "$target" add -- clamp.py requirement.md tests/test_clamp.py
git -C "$target" -c user.name=AeroForge -c user.email=example@aeroforge.invalid \
    -c core.hooksPath=/dev/null -c commit.gpgsign=false commit --quiet -m 'Initialize clamp example'
