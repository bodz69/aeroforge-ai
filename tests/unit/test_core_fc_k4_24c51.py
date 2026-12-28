import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_command_name():
    from aeroforge.core.fc.link_name import name

    assert name({}) == ""
    for c in (None, False, ["ARM"], {}, "DISARM", "CLEAR_FS", "SET_PARAMS", "LAND "):
        assert name(dict(command=c)) == ""
    for c in ("ARM", "START", "HOLD", "RTL", "LAND", "UPLOAD_MISSION"):
        assert name(dict(command=c)) == c
        for field in ("params", "inputs", "extra"):
            assert name({"command": c, field: 2}) == (c if c == "UPLOAD_MISSION" else "")


if __name__ == "__main__":
    test_command_name()
