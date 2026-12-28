import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_receiver():
    from aeroforge.core.fc.link import Link
    from aeroforge.domain.uav import canonical_contract_json as encode

    calls = []

    class Probe:
        def apply(self, body, now, health, position, velocity=(0., 0., 0.)):
            calls.append((body, now, health["LINK"], position))
            return "LINK_MODE"

    link = Link(Probe())
    pos = (2., 4., -3.)
    health = {"LINK": False}

    def receive(seq, t, now, cmd=False, version=1, flip=0):
        frame = dict(version=version, seq=seq, sim_s=t, type="COMMAND" if cmd else "HEARTBEAT",
                     body={"command": "ARM"} if cmd else {})
        raw = encode(dict(frame, crc32=zlib.crc32(encode(frame)) ^ flip))
        return link.receive(raw, now, health, pos)

    assert not link.alive(0)
    assert receive(0, 0, 0) is None and link.alive(1) and not link.alive(1.01)
    for version, flip in [(2, 0), (1, 1)]:
        assert receive(1, 1, 1, True, version, flip) == dict(seq=-1, result="LINK_FRAME")
    for seq, t in [(0, 1), (1, 1.1)]:
        assert receive(seq, t, 1, True) == dict(seq=seq, result="LINK_STALE")
    assert not calls
    assert receive(1, 1, 1, True) == dict(seq=1, result="LINK_MODE")
    assert calls == [({"command": "ARM"}, 1, True, pos)] and health == {"LINK": False}
    assert receive(1, 1, 1, True) == dict(seq=1, result="LINK_STALE")
    assert receive(2, 1, 3, True) == dict(seq=2, result="LINK_STALE")
    assert len(calls) == 1
    assert receive(0, 3, 3) == dict(seq=0, result="LINK_STALE")
    assert not link.alive(3)
    assert receive(2, 3, 3, True) == dict(seq=2, result="LINK_MODE") and not calls[-1][2]
    assert not link.alive(3)
    assert receive(3, 3, 4) is None and link.alive(4)
    assert not link.alive(2.99) and not link.alive(4.01)
    assert receive(4, 4, 4, flip=1) == dict(seq=-1, result="LINK_FRAME")
    assert not link.alive(4.01)
    assert receive(4, 4.1, 4) == dict(seq=4, result="LINK_STALE")
    assert receive(4, 4.1, 4.1) is None and link.alive(4.1)
    assert receive(9, 4.1, 4.1, True) == dict(seq=9, result="LINK_MODE")
    assert receive(8, 4.1, 4.1, True) == dict(seq=8, result="LINK_STALE")
    assert len(calls) == 3 and health == {"LINK": False}


if __name__ == "__main__":
    test_receiver()
