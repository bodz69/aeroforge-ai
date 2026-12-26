#!/bin/bash
# AeroForge guardian: keep AeroForge's own user units running and hold its 7 GB VRAM on GPU 1.
# Never stops or touches any process that is not AeroForge's own. Runs every minute from a systemd user
# timer AND from the user crontab, so stopping one does not disable it. Logs every restore.
set -u
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
LOG=/opt/aeroforge/logs/guard.log
GPU=1
NEED_MB=7300
OLLAMA=http://127.0.0.1:11436
MODEL=qwen3.5:latest
exec 9>/opt/aeroforge/runtime/guard.lock
flock -n 9 || exit 0
ts() { date '+%Y-%m-%dT%H:%M:%S%z'; }
event() {  # level, text -> dashboard feed (best effort)
  /opt/aeroforge/venv/bin/python - "$1" "$2" <<'PY' 2>/dev/null || true
import sqlite3, sys, datetime
db = sqlite3.connect("/opt/aeroforge/data/state.sqlite3", timeout=5)
try:
    db.execute("INSERT INTO aero_events (at, level, type, text) VALUES (?, ?, 'guard', ?)",
               (datetime.datetime.now().astimezone().isoformat(timespec="seconds"), sys.argv[1], sys.argv[2]))
    db.commit()
except sqlite3.Error:
    pass
PY
}
for unit in aeroforge-ollama.service aeroforge-worker.service aeroforge-watchdog.timer aeroforge-guard.timer aeroforge-api.service aeroforge-requests.service $(test -f /opt/aeroforge/runtime/learner.enabled && echo aeroforge-learner.service); do
  if ! systemctl --user is-active --quiet "$unit"; then
    systemctl --user enable --now "$unit" >/dev/null 2>&1
    state=$(systemctl --user is-active "$unit")
    echo "$(ts) restored $unit -> $state (was stopped by someone else or crashed)" >> "$LOG"
    event warn "Bảo vệ: $unit bị dừng từ bên ngoài, đã tự khôi phục ($state)"
  fi
done
# Hold the model resident on GPU 1 once there is room; never force it onto CPU.
ps_json=$(curl -s -m 5 "$OLLAMA/api/ps")
if printf '%s' "$ps_json" | grep -q "\"$MODEL\""; then
  loaded=1
else
  loaded=0
fi
free=$(nvidia-smi -i "$GPU" --query-gpu=memory.free --format=csv,noheader,nounits 2>/dev/null | tr -d ' ')
# CPU fallback: when the model runs (partly) on CPU and GPU 1 has room again, reload it onto the GPU.
on_gpu=$(printf '%s' "$ps_json" | /opt/aeroforge/venv/bin/python -c 'import json,sys
try:
    m=[x for x in json.load(sys.stdin).get("models",[]) if x.get("name")==sys.argv[1]]
    print(1 if m and m[0].get("size_vram",0)>=m[0].get("size",1) else 0)
except Exception:
    print(0)' "$MODEL" 2>/dev/null)
if [ "$loaded" = 1 ] && [ "$on_gpu" != 1 ] && [ -n "$free" ] && [ "$free" -ge "$NEED_MB" ]; then
  curl -s -m 30 -o /dev/null "$OLLAMA/api/generate" -d "{\"model\":\"$MODEL\",\"keep_alive\":0}"
  sleep 5
  loaded=0
  echo "$(ts) moving model from CPU to GPU $GPU (free ${free} MiB)" >> "$LOG"
fi
if [ "$loaded" = 1 ] || { [ -n "$free" ] && [ "$free" -ge "$NEED_MB" ]; }; then
  curl -s -m 170 -o /dev/null "$OLLAMA/api/generate" \
    -d "{\"model\":\"$MODEL\",\"keep_alive\":-1,\"options\":{\"num_ctx\":32768}}"
  if [ "$loaded" = 0 ]; then
    echo "$(ts) reserved ~7 GB on GPU $GPU (free was ${free} MiB)" >> "$LOG"
    event success "Bảo vệ: đã giữ chỗ 7 GB VRAM trên GPU $GPU cho AeroForge"
  fi
else
  last=$(tail -1 "$LOG" 2>/dev/null)
  case "$last" in *"waiting for GPU"*) ;; *)
    echo "$(ts) waiting for GPU $GPU: free ${free:-?} MiB < $NEED_MB MiB (held by another process)" >> "$LOG"
    event warn "Bảo vệ: GPU $GPU đang bị tiến trình khác chiếm (${free:-?} MiB trống), sẽ giữ chỗ ngay khi có 7 GB";;
  esac
fi
