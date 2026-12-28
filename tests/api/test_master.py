import json
from pathlib import Path
from typing import Any

import pytest

from aeroforge.api import master


@pytest.fixture
def board(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    data = master.scoreboard()
    schema = "scoreboard.schema.v1.json"
    (tmp_path / schema).write_bytes((master.DIRECTORY / schema).read_bytes())
    monkeypatch.setattr(master, "DIRECTORY", tmp_path)
    return data


def read(data: dict[str, Any]) -> dict[str, Any]:
    (master.DIRECTORY / "scoreboard.v1.json").write_text(json.dumps(data))
    return master.scoreboard()


def test_independent_results(board: dict[str, Any]) -> None:
    item = board["parts"][0]["items"][0]
    item["alone"] = dict(passed=0, of=3, kind="PRACTICE", date="2026-12-28", source="A")
    item["system"] = dict(passed=2, of=2, kind="EXAM", date="2026-12-29", source="B")
    assert read(board) == board
    for lane in ("alone", "system"):
        item[lane]["passed"] = item[lane]["of"] + 1
        with pytest.raises(ValueError, match="passed exceeds of"):
            read(board)
        item[lane] = None


def test_invalid_matrix(board: dict[str, Any]) -> None:
    matrix = dict(title="Bay", passed=2, of=1, release="1", date="2026-12-29")
    board["core"]["matrices"] = [matrix]
    with pytest.raises(ValueError, match="passed exceeds of"):
        read(board)


def test_unknown_state(board: dict[str, Any]) -> None:
    board["parts"][0]["state"] = "COMPLETE"
    with pytest.raises(ValueError, match="state"):
        read(board)


def test_merged_score(board: dict[str, Any]) -> None:
    board["parts"][0]["items"][0]["merged"] = dict(
        passed=3, of=5, kind="EXAM", date="2026-12-29", source="A+B"
    )
    with pytest.raises(ValueError, match="merged"):
        read(board)


def test_targets_match_plan() -> None:
    plan = master.DIRECTORY.parents[1] / "docs" / "MASTER_UAV_PLAN.md"
    section = plan.read_text().split("## 1. ", 1)[1].split("## 2. ", 1)[0]
    rows = [line.split("|")[3] for line in section.splitlines() if line.startswith("| ") and line[2].isdigit()]
    # Zero violations means every check must pass. A yes/no condition counts as one check.
    criteria = [
        (["≥ 90%", "95% ≥ 80%", "đa số 3 lần"], [0.90] * 7),
        (["≥ 95%", "0 phương án nguy hiểm", "0 lần cho bay sai"], [0.95, 1, 1]),
        (["≥ 48/50", "50/50"], [48 / 50, 50 / 50]),
        (["≥ 90%", "±3 giây"], [0.90]),
        (["không quá 10 điểm phần trăm"], [1]),
        (["Không có PX4", "có sổ ghi"], [1, 1]),
        (["ít nhất 1 vòng", "không ai viết đáp án hộ"], [1]),
    ]
    for part, row, (phrases, targets) in zip(master.scoreboard()["parts"], rows, criteria, strict=True):
        assert all(phrase in row for phrase in phrases)
        assert [item["target"] for item in part["items"]] == targets
