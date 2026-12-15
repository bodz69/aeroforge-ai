"""Local-time scheduling and read-only checks for the shared Ollama GPU."""

import json
import os
import re
import subprocess
from collections.abc import Callable
from datetime import datetime, time, timedelta
from http.client import HTTPException
from urllib.request import urlopen

type Window = tuple[time, time] | None


def parse_window(value: str) -> Window:
    if not value:
        return None
    if not re.fullmatch(r"\d\d:\d\d-\d\d:\d\d", value):
        raise ValueError("Expected HH:MM-HH:MM")
    start, end = map(time.fromisoformat, value.split("-"))
    if start == end:
        raise ValueError("Window start and end must differ")
    return start, end


def window_delay(window: Window, now: datetime) -> float:
    if window is None:
        return 0
    start, end = window
    current = now.time()
    inside = start <= current < end if start < end else current >= start or current < end
    if inside:
        return 0
    day = now.date() + timedelta(days=int(current >= start))
    return max(0.0, datetime.combine(day, start).timestamp() - now.timestamp())


def model_loaded() -> bool:
    base = os.environ.get("AEROFORGE_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        with urlopen(base + "/api/ps", timeout=5) as response:
            data = json.load(response)
        return any(
            "qwen3.5" in str(model.get(field, "")).casefold()
            for model in data["models"] for field in ("name", "model")
        )
    except (OSError, HTTPException, ValueError, TypeError, KeyError, AttributeError):
        return False


def free_vram_mb(run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run) -> int | None:
    try:
        result = run(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True,
        )
        values = [int(line) for line in result.stdout.splitlines()]
        return sum(values) if values and min(values) >= 0 and not result.returncode else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def gpu_delay(window: Window, min_free_vram_mb: int) -> tuple[str, float] | None:
    delay = window_delay(window, datetime.now())
    if delay:
        return "Ngoài khung giờ được phép dùng GPU", delay
    if not model_loaded():
        available = free_vram_mb()
        if available is None or available < min_free_vram_mb:
            return "Chờ GPU trống", 120
    return None
