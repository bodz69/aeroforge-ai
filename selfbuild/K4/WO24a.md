# WO24a — AeroLink ground frame decoding
Only create src/aeroforge/core/fc/link_decode.py. Define decode(raw: bytes) -> dict[str, Any] using typing.Any.
Input is one canonical JSON frame without newline. Raise ValueError on ALL invalid input, including nonobjects, bad UTF-8, duplicate keys, nonfinite numbers, extra keys, invalid types. Success returns the full decoded dict including crc32. No I/O.
Canonical bytes are UTF-8 JSON sorted keys, compact separators comma and colon, ensure_ascii=False, allow_nan=False. Require canonical round trip equality (also rejects duplicates).
Exactly six fields. version exact int 1, seq exact int >=0, sim_s finite nonnegative int or float, type string HEARTBEAT or COMMAND, body dict, crc32 exact int equal to zlib.crc32 of canonical bytes of the other five fields. Never accept booleans as numbers. HEARTBEAT requires empty body. COMMAND body validation comes later. Sensor data only, no simulator.
## Acceptance
- tests/selfbuild/test_wo24a.py, Ruff and strict mypy pass.
