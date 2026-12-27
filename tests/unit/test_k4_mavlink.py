import json
import struct
import zlib

import pytest

from scripts.k4_mavlink import export


def test_outbound_only():
    def line(kind, t):
        row = dict(sim_s=t, armed=True, lat=0.001, lon=-0.002, rel_alt=8, vx=1, vy=-2, vz=-0.5,
                   voltage_v=22.5, current_a=8., battery=80)
        frame = dict(version=1, type=kind, seq=1, body=row, sim_s=t)
        crc = zlib.crc32(json.dumps(frame, sort_keys=True, separators=(",", ":")).encode())
        return json.dumps(dict(frame, crc32=crc))

    frames = list(export([line("COMMAND", 0), line("TELEMETRY", 0), line("TELEMETRY", 0.1)], "hexa_x_8kg"))
    assert [f[5] for f in frames] == [0, 1, 33, 33]
    assert [f[1] for f in frames] == [9, 31, 28, 28]
    for i, frame in enumerate(frames):
        assert frame[0] == 254 and frame[2] == i
        crc = 65535
        for byte in frame[1:-2] + bytes([{0: 50, 1: 124, 33: 104}[frame[5]]]):
            crc ^= byte
            for _ in range(8):
                crc = (crc >> 1) ^ (0x8408 if crc & 1 else 0)
        assert int.from_bytes(frame[-2:], "little") == crc
    assert struct.unpack("<IBBBBB", frames[0][6:-2]) == (0, 13, 0, 128, 4, 3)
    assert struct.unpack("<IiiiihhhH", frames[-1][6:-2]) == (100, 10000, -20000, 8000, 8000, 100, -200, -50, 65535)
    assert frames[1][-3] == 80
    with pytest.raises(ValueError):
        list(export([line("TELEMETRY", 0).replace("22.5", "22.6")], "quad_x_2kg"))
