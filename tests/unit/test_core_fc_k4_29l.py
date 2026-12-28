import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_receive_velocity():
    import json
    import zlib

    from aeroforge.core.fc.link import Link

    seen = []

    class Commands:
        def apply(self, *given):
            seen.append(given)
            return "accepted"

    def frame(seq):
        body = {"body": {"command": "HOLD"}, "seq": seq, "sim_s": 1.0, "type": "COMMAND", "version": 1}

        def encode(value):
            return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

        return encode({**body, "crc32": zlib.crc32(encode(body))})

    link = Link(Commands())
    here = (30., 0., -9.)
    assert link.receive(frame(0), 1.1, {"GPS": True}, here) == {"seq": 0, "result": "accepted"}
    assert link.receive(frame(1), 1.1, {"GPS": True}, here, (9., 1., 0.)) == {"seq": 1, "result": "accepted"}
    assert [s[0] for s in seen] == [{"command": "HOLD"}] * 2 and all(s[1:4] == (1.1, {"GPS": True, "LINK": False}, here) for s in seen)
    assert seen[0][4] == (0., 0., 0.) and seen[1][4] == (9., 1., 0.)
    assert link.receive(frame(1), 1.1, {}, here, (9., 1., 0.)) == {"seq": 1, "result": "LINK_STALE"} and len(seen) == 2


if __name__ == "__main__":
    test_receive_velocity()
