#!/bin/bash
# Run via systemd-run --user on wisdom1 from the dedicated K4 checkout.
set -euo pipefail
py=$HOME/.local/share/uv/python/cpython-3.12.16-linux-x86_64-gnu
runtime=$HOME/aeroforge-srv/runtime
out=${1:?fresh output directory}
if [[ -e "$runtime/GPU_OWNER" && "$(cat "$runtime/GPU_OWNER")" != free ]]; then
    echo 'GPU reserved' >&2
    exit 1
fi
mkdir "$out"
exec "$HOME/.local/bin/bwrap" --die-with-parent --unshare-pid --clearenv \
    --ro-bind /usr/lib /usr/lib --ro-bind /usr/lib64 /usr/lib64 --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --ro-bind "$py" /python --ro-bind "$PWD" /repo --ro-bind "$runtime" /runtime \
    --bind "$out" /output --proc /proc --dev /dev --tmpfs /tmp --chdir /repo \
    --setenv PATH /python/bin --setenv PYTHONPATH /repo/src:/repo --setenv GPU_OWNER_FILE /runtime/GPU_OWNER \
    --setenv AEROFORGE_OLLAMA_URL http://127.0.0.1:11436 --setenv AEROFORGE_UAV_LESSONS off \
    /python/bin/python3.12 -B -S -m scripts.k4_goals
