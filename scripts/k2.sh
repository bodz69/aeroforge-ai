#!/usr/bin/env bash
# Run sim6 under the exact contract image. No SITL entrypoint or network.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
out=${1:?usage: scripts/k2.sh NEW_OUTPUT_DIRECTORY [JOBS]}
mkdir -p -- "$(dirname -- "$out")"
mkdir -- "$out"
out=$(realpath -- "$out")
image="px4io/px4-sitl-gazebo@$(python3 -c 'import json; print(json.load(open("policies/uav.v1.json"))["allowed_image_digest"])')"
docker run --rm --pull=never --network none --read-only --cap-drop=ALL --security-opt=no-new-privileges \
    --user "$(id -u):$(id -g)" --entrypoint python3 -e PYTHONPATH=/af/src \
    -v "$PWD/src:/af/src:ro" -v "$PWD/contracts:/af/contracts:ro" -v "$PWD/policies:/af/policies:ro" \
    -v "$out:/out:rw" "$image" -B -m aeroforge.core.k2 /out/campaign --jobs "${2:-10}"
