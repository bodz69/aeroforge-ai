"""Export a recorded AeroLink stream as outbound MAVLink 1 packets on stdout."""

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path

CRC_EXTRA = {0: 50, 1: 124, 33: 104}


def packet(seq, kind, payload):
    header = bytes((len(payload), seq % 256, 1, 1, kind))
    crc = 0xFFFF
    for octet in header + payload + bytes([CRC_EXTRA[kind]]):
        low = octet ^ (crc & 255)
        low ^= (low << 4) & 255
        crc = (crc >> 8) ^ (low << 8) ^ (low << 3) ^ (low >> 4)
    return b"\xfe" + header + payload + struct.pack("<H", crc)


def export(lines, vehicle):
    vehicle_type = {"quad_x_2kg": 2, "hexa_x_8kg": 13}[vehicle]
    seq = 0
    last_second = -1
    for line in lines:
        frame = json.loads(line)
        crc = frame.pop("crc32")
        raw = json.dumps(frame, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
        if frame["version"] != 1 or zlib.crc32(raw) != crc:
            raise ValueError("Invalid AeroLink record")
        if frame["type"] != "TELEMETRY":
            continue
        r = frame["body"]
        t = r["sim_s"]
        if int(t) != last_second:
            last_second = int(t)
            mode, status = (128, 4) if r["armed"] else (0, 3)
            yield packet(seq, 0, struct.pack("<IBBBBB", 0, vehicle_type, 0, mode, status, 3))
            seq += 1
            yield packet(seq, 1, struct.pack(
                "<IIIHHh6Hb", 0, 0, 0, 0, round(r["voltage_v"]*1000), round(r["current_a"]*100),
                0, 0, 0, 0, 0, 0, round(r["battery"]),
            ))
            seq += 1
        # The simulation origin is at sea level. NED velocities are in cm/s.
        altitude = round(r["rel_alt"] * 1000)
        yield packet(seq, 33, struct.pack(
            "<IiiiihhhH", round(t*1000), round(r["lat"]*1e7), round(r["lon"]*1e7), altitude, altitude,
            round(r["vx"]*100), round(r["vy"]*100), round(r["vz"]*100), 65535,
        ))
        seq += 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence", type=Path)
    directory = parser.parse_args().evidence
    manifest = json.loads((directory / "manifest.json").read_bytes())
    with (directory / "aerolink.jsonl").open("rb") as stream:
        for message in export(stream, manifest["simulator"]["vehicle_id"]):
            sys.stdout.buffer.write(message)
