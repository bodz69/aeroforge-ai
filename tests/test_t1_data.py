"""T1 data isolation and deterministic replay."""

import json

import pytest

from scripts.t1 import data


def test_t1_replay(tmp_path):
    raw = data.build()
    rows = [json.loads(line) for line in raw.splitlines()]
    assert len(rows) == 485
    assert sum(row["source"] == "dev" for row in rows) == 245
    assert {row["skill"] for row in rows if row["source"] == "train"} == set(data.SEEDS)
    path = tmp_path / "train.jsonl"
    path.write_bytes(raw)
    data.check_file(path, raw)
    path.write_bytes(raw.replace(b"assistant", b"tampered", 1))
    with pytest.raises(ValueError, match="differs"):
        data.check_file(path, raw)


@pytest.mark.parametrize("name", data.SIZES)
def test_t1_rejects_relabelled_task(name):
    frozen = data.bank(name, "holdout")[0]
    disguised = dict(frozen, split="dev", task_id="new", reference={}, family="new")
    with pytest.raises(ValueError, match="Frozen overlap"):
        data.check_overlap([disguised])


def test_t1_rejects_changed_goal_with_frozen_inputs():
    row = data.bank("charge", "holdout")[0]
    with pytest.raises(ValueError, match="Frozen overlap"):
        data.check_overlap([dict(row, task_id="other", goal="different", split="train")])


def test_t1_rejects_seed_reuse(monkeypatch):
    monkeypatch.setitem(data.SEEDS, "charge", 20261229)
    with pytest.raises(ValueError, match="seed"):
        data.bank("delivery_route", "dev")
