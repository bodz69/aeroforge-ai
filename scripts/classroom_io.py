"""Strict one-object UTF-8 pipes shared by the two classroom commands."""

import json
import subprocess
import sys


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


def decode(data):
    value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    if not isinstance(value, dict):
        raise ValueError("Expected one JSON object")
    # Reject non-finite numbers and lone surrogates, including inside diagnostics.
    json.dumps(value, allow_nan=False, ensure_ascii=False).encode()
    return value


def serve(handle):
    try:
        result = handle(decode(sys.stdin.buffer.read()))
        sys.stdout.buffer.write(json.dumps(result, allow_nan=False, ensure_ascii=False).encode() + b"\n")
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, RecursionError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0
