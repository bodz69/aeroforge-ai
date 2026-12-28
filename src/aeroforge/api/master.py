"""Read the lead's published results, independently of the live dashboard."""

import json
from datetime import date
from pathlib import Path
from typing import Any

from aeroforge.application.model_schema import load_schema, validate

DIRECTORY = Path(__file__).resolve().parents[3] / "contracts" / "master"


def _check_result(result: dict[str, Any]) -> None:
    date.fromisoformat(result["date"])
    if result["passed"] > result["of"]:
        raise ValueError("passed exceeds of")


def scoreboard() -> dict[str, Any]:
    board: dict[str, Any] = json.loads((DIRECTORY / "scoreboard.v1.json").read_bytes())
    validate(board, load_schema(DIRECTORY, "scoreboard.schema.v1"))

    # Cross-field constraints and calendar dates are outside our schema subset.
    date.fromisoformat(board["updated"])
    for index, part in enumerate(board["parts"], start=1):
        if part["id"] != index:
            raise ValueError("Expected exam parts 1 through 7 in order")
        for item in part["items"]:
            for lane in ("alone", "system"):
                if item[lane] is not None:
                    _check_result(item[lane])
    for matrix in board["core"]["matrices"]:
        _check_result(matrix)
    return board
