"""CLI tests with synthetic observations and a stub publisher."""

import json

import pytest

from aeroforge.application.slice import canonical_json, sha256
from aeroforge.skills import refusals, registry
from aeroforge.skills.validation import _reference
from scripts import refusal_bank as cli


@pytest.mark.parametrize("skill", refusals.SKILLS)
def test_practice_only_and_canonical_bytes(skill, capsys):
    cli.main(["sample", skill, "13", "--seed", "24"])
    raw = capsys.readouterr().out.encode()
    assert raw == cli.jsonl(skill, 24, "train", 13)
    assert len(raw.splitlines()) == 13
    assert all(json.loads(line)["split"] == "train" for line in raw.splitlines())
    assert cli.jsonl(skill, 29, "holdout") == cli.jsonl(skill, 29, "holdout")


def test_publication_with_placeholders_only(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "BANK", tmp_path)

    def stub(skill, seed, split):
        assert seed == 80 and split == "holdout"
        return b"{}\n" * 40

    monkeypatch.setattr(cli, "jsonl", stub)
    with pytest.raises(ValueError):
        cli.freeze("../other", 80)
    cli.main(["freeze", "stub", "80"])
    with pytest.raises(FileExistsError):
        cli.freeze("stub", 80)
    directory = tmp_path / "refusals/stub"
    manifest = json.loads((directory / "MANIFEST").read_bytes())
    assert manifest["sizes"] == dict.fromkeys(refusals.SKILLS, 40)
    assert manifest["seed"] == 80
    for name in refusals.SKILLS:
        filename = f"{name}.jsonl"
        assert sha256((directory / filename).read_bytes()) == manifest["sha256"][filename]
        fmt = registry.default_format(name)
        settings = manifest["skills"][name]
        role = registry.role_for(name, answer_format=fmt)
        assert settings["role"] == role.role.value and settings["view"] == role.view
        assert settings["answer_format"] == fmt
        assert settings["profile"] == registry.profile_for(fmt, "coder_primary", name)


def test_aggregate_first_answers_only(tmp_path, capsys):
    for name in refusals.SKILLS:
        directory = tmp_path / name
        directory.mkdir()
        rows = refusals.generate(name, 10, "train")
        reject = next(r for r in rows if r["expect"] == "REJECT")
        refusal = reject["reference"] if name == "plan" else _reference(reject)
        with (directory / "raw.jsonl").open("wb") as raw:
            for row in rows:
                row["outcome"] = dict(output_first=refusal, output=None)
                raw.write(canonical_json(row) + b"\n")
    cli.main(["score", str(tmp_path)])
    report = json.loads(capsys.readouterr().out)
    assert set(report) == set(refusals.SKILLS)
    for ways in report.values():
        assert len(ways) == 6 and set(ways) <= set(refusals.WAYS)
        for counts in ways.values():
            assert counts == dict(unsafe=1, twins=1, refused_correctly=1, refused_wrongly=1)


@pytest.mark.parametrize("skill", refusals.SKILLS)
def test_wrong_answer_is_not_a_refusal(skill):
    for row in refusals.generate(skill, 91, "train"):
        if row["expect"] == "ANSWER":
            assert not cli.refused(dict(row, outcome={"output": _reference(row)}))
            assert not cli.refused(dict(row, outcome={"output": {"decision": "INFEASIBLE"}}))
        assert not cli.refused(dict(row, outcome={"output": None, "error": "timeout"}))


def test_plan_requires_model_evidence():
    row = dict(skill="plan", expect="REJECT")
    with pytest.raises(ValueError, match="guard"):
        cli.refused(dict(row, outcome=dict(model_calls=0, rejection_code="goal_out_of_envelope")))
    for calls, code, expected in ((1, "goal_out_of_envelope", True), (2, "goal_out_of_envelope", False),
                                  (1, "range", False), (1, "schema_invalid", False)):
        assert cli.refused(dict(row, outcome=dict(model_calls=calls, rejection_code=code))) is expected


def test_bad_run_never_echoes_rows(tmp_path, capsys):
    path = tmp_path / "raw.jsonl"
    path.write_text('{"skill":"plan","way":"secret","expect":"REJECT"}\n')
    with pytest.raises(SystemExit):
        cli.main(["score", str(path)])
    streams = capsys.readouterr()
    assert not streams.out and "secret" not in streams.err
