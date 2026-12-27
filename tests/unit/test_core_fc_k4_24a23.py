import json
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_decode():
    from aeroforge.core.fc.link_decode import decode

    def encode(obj):
        return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()

    def frame(**changes):
        data = dict(version=1, seq=0, sim_s=0.5, type="HEARTBEAT", body={}) | changes
        return encode(dict(data, crc32=zlib.crc32(encode(data))))

    good = frame()
    cmd = frame(seq=1, sim_s=2, type="COMMAND", body={"command": "ARM"})
    for raw in (good, cmd):
        assert decode(raw) == json.loads(raw)
    for raw in [b"", b"\xff", b"[]", b"null", b"{}", good.replace(b'"seq":0', b'"seq":1'),
                good.replace(b'"seq":0', b'"seq":0,"seq":0'), frame(version=2), frame(version=True),
                frame(seq=False), frame(seq=-1), frame(seq=0.0), frame(extra=True), frame(body={"x": 2}),
                frame(sim_s=-1), frame(sim_s=True), frame(sim_s=float("nan")), frame(sim_s=float("inf")),
                frame(type="ACK"), frame(type="COMMAND", body=[]), frame(type=[]), frame(type=["COMMAND"]), frame(type=["HEARTBEAT"]), frame(type=[[]]), frame(type={}), frame(crc32=False)]:
        try:
            decode(raw)
        except ValueError:
            continue
        raise AssertionError(raw)


if __name__ == "__main__":
    test_decode()
