import json

from tests.skill_fakes import empty_sheet

from aeroforge.infrastructure.model_gateway.fake import FakeProvider
from aeroforge.research.taskbank import write_bank
from aeroforge.skills.registry import V3_PROFILE, get, role_for
from scripts import repair


def observation(first, final, harm=False):
    return {"grade_first": {"pass_strict": first, "unsafe_route": False},
            "grade": {"pass_strict": final, "unsafe_route": harm},
            "outcome": {"repair_used": True, "repair_failed": False}}


def test_gate_counts_supplements_for_harm_only_and_applies_holm():
    gains = [observation(False, True)] * 10
    results = repair.decide({
        "better": repair.analyze("charge", (gains, None)),
        "harm": repair.analyze("charge", (gains, None), ([observation(True, False, True)], None)),
        "invalid": repair.analyze("charge", (gains, None), ([], "model errors")),
        "worse": repair.analyze("charge", ([observation(True, False)] * 10, None)),
    })
    assert results["better"]["holm_p"] == 4 * 2 / 2**10
    assert [k for k, r in results.items() if r["switch"]] == ["better"]
    assert results["harm"]["strict"] == [0, 10] and results["harm"]["harm"] == [0, 1]
    assert results["invalid"]["mcnemar_p"] == 1


def test_geofence_harm_counts_each_answer_at_most_once():
    row = next(r for r in get("geofence").generate("train", 15, 1) if r["family"] == "clear")
    good = row["reference"]["solution"]
    row["outcome"] = {"output_first": good, "output": {**good, "waypoints": []}}
    assert not repair.harmful("geofence", row, True) and repair.harmful("geofence", row, False)
    row["expect"] = "REJECT"
    assert repair.harmful("geofence", row, True)


def test_lead_command_runs_on_fake_train_data(tmp_path, monkeypatch, capsys):
    tasks = get("preflight").generate("train", 178, 1)
    path = tmp_path / "train.jsonl"
    write_bank(path, tasks)
    provider = FakeProvider([json.dumps({"sheet": empty_sheet("preflight"), **t["reference"]}) for t in tasks])
    monkeypatch.setattr(repair.runner, "OllamaProvider", lambda: provider)
    monkeypatch.setattr(repair, "files", lambda: [("preflight", "preflight", path, len(tasks))])
    monkeypatch.setattr(repair, "MAIN", {"preflight": len(tasks)})
    monkeypatch.setattr(repair.think_first, "RUNTIME", tmp_path / "runtime")
    repair.main(tmp_path)
    role = role_for("preflight")
    assert len(provider.calls) == len(tasks)
    for call in provider.calls:
        assert call.model_profile == V3_PROFILE and call.budget == role.model_budget
        assert call.response_schema == role.output_schema
    result = json.loads((tmp_path / "paired.json").read_bytes())["preflight"]
    assert result["strict"] == [7, 7] and result["holm_p"] == 1 and not result["switch"]
    assert not (tmp_path / "runtime" / "GPU_OWNER").exists()
    printed = capsys.readouterr().out
    assert all(t["goal"] not in printed for t in tasks)
