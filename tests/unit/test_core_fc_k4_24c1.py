import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_upload():
    from aeroforge.core.fc.link_upload import upload

    mission = dict(speed=1, pts=[{"n": 2, "e": 3}])
    body = dict(command="UPLOAD_MISSION", inputs=dict(pts=[{"e": 3, "n": 2}], speed=1))
    assert upload(body, mission, False, "DISARMED") == "accepted"
    for b in (body, {}, body | dict(extra=1), body | dict(inputs=mission | dict(speed=True))):
        for loaded, mode in [(True, "DISARMED"), (False, "ARMED")]:
            assert upload(b, mission, loaded, mode) == "LINK_MODE"
        if b is not body:
            assert upload(b, mission, False, "DISARMED") == "LINK_MISSION"


if __name__ == "__main__":
    test_upload()
