import json
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_wire():
    from aeroforge.core.fc.link_wire import wire
    from aeroforge.domain.uav import canonical_contract_json as encode

    import inspect
    from typing import Any, get_type_hints

    assert get_type_hints(wire)["return"] == dict[str, Any]
    assert "print(" not in inspect.getsource(sys.modules[wire.__module__])
    data = dict(body={"command": "Tải"}, seq=1)
    full = dict(data, crc32=zlib.crc32(encode(data)))
    raw = encode(full)
    assert wire(raw) == full
    for bad in (b"", b"\xff", b"{}", b"[]", b"null", raw+b" ", raw.replace(b'"seq":1', b'"seq":1,"seq":1'),
                encode(data), encode(dict(full, seq=2)), encode(dict(full, crc32=True)),
                encode(dict(full, crc32=float(full["crc32"]))), json.dumps(full).encode(),
                b"[" * 1500 + b"]" * 1500):
        try:
            wire(bad)
        except ValueError:
            continue
        raise AssertionError("accepted invalid frame")


if __name__ == "__main__":
    test_wire()
