"""Load immutable model profiles and fingerprint the registry bytes."""

import hashlib
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from aeroforge.domain.model import ModelProfile

MODEL_CONTRACTS = Path(__file__).resolve().parents[3] / "contracts" / "model"
_SAMPLING = {"temperature", "top_p", "top_k", "presence_penalty"}


@dataclass(frozen=True, slots=True)
class ModelRegistry:
    entries: Mapping[str, ModelProfile]
    sha256: str

    @classmethod
    def load(cls, path: Path = MODEL_CONTRACTS / "registry.json") -> "ModelRegistry":
        raw = path.read_bytes()
        data = json.loads(raw)
        if not isinstance(data, list):
            raise ValueError("Model registry must be a list of profiles")
        entries: dict[str, ModelProfile] = {}
        for row in data:
            if not isinstance(row, dict):
                raise ValueError("Model registry entries must be objects")
            entry = ModelProfile(**row)
            for value in (
                entry.profile, entry.provider, entry.model_id, entry.revision,
                entry.quantization, entry.runtime_version, entry.license, entry.tool_call_mode,
            ):
                if not isinstance(value, str) or not value:
                    raise ValueError("Model registry string fields must be nonempty")
            for optional in (entry.eval_snapshot, entry.fallback):
                if optional is not None and (not isinstance(optional, str) or not optional):
                    raise ValueError("Optional model registry fields must be null or nonempty strings")
            if not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", entry.revision):
                raise ValueError(f"Invalid SHA-256 revision for profile {entry.profile}")
            if type(entry.thinking) is not bool:
                raise ValueError(f"Invalid thinking flag for profile {entry.profile}")
            if entry.sampling is not None and (
                type(entry.sampling) is not dict or not entry.sampling or entry.sampling.keys() - _SAMPLING
                or any(type(value) not in (int, float) or not 0 <= value < math.inf for value in entry.sampling.values())
            ):
                raise ValueError(f"Invalid sampling for profile {entry.profile}")
            if type(entry.context_cap) is not int or entry.context_cap < 1:
                raise ValueError(f"Invalid context cap for profile {entry.profile}")
            if entry.profile in entries:
                raise ValueError(f"Duplicate model profile {entry.profile}")
            entries[entry.profile] = entry
        for entry in entries.values():
            if entry.fallback is not None and (
                entry.fallback == entry.profile or entry.fallback not in entries
            ):
                raise ValueError(f"Invalid fallback for profile {entry.profile}")
        return cls(MappingProxyType(entries), hashlib.sha256(raw).hexdigest())
