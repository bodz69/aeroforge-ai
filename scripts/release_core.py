"""PYTHONPATH=src python scripts/release_core.py RELEASE_ID      Pins the core and both runners in the policies."""

import json
import sys

from aeroforge.application import core_admission_v3 as v3
from aeroforge.domain.core_release import POLICY, RELEASE, build

if __name__ == "__main__":
    release = build(sys.argv[1])
    pins = dict(release_id=release["id"], release_sha256=release["sha256"])
    policies = [(POLICY, pins), (v3.POLICY, dict(pins, runner_sha256=v3.runner_sha256()))]
    for path, data in [(RELEASE, release), *((p, json.loads(p.read_bytes()) | new) for p, new in policies)]:
        path.write_text(json.dumps(data, indent=2) + "\n")
