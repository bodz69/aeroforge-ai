#!/usr/bin/env bash
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
unset PYTHONPATH AMENT_PREFIX_PATH
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

if [[ ! -x .venv/bin/python ]]; then
    python3.12 -m venv .venv
fi

if [[ ${CI_SKIP_INSTALL:-0} != 1 ]]; then
    .venv/bin/python -m pip install -e '.[dev]'
fi
.venv/bin/ruff check
.venv/bin/mypy src
.venv/bin/lint-imports
.venv/bin/python -m pytest -q "$@"
