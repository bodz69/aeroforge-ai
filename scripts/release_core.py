"""PYTHONPATH=src python scripts/release_core.py RELEASE_ID"""

import json
import sys

from aeroforge.domain.core_release import POLICY, RELEASE, build

if __name__ == "__main__":
    release = build(sys.argv[1])
    policy = json.loads(POLICY.read_bytes())
    policy.update(release_id=release["id"], release_sha256=release["sha256"])
    for path, data in [(RELEASE, release), (POLICY, policy)]:
        path.write_text(json.dumps(data, indent=2) + "\n")
