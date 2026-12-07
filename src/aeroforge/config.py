"""Environment-backed application settings."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    data_dir: Path = Path("./var")

    @classmethod
    def from_env(cls) -> "Settings":
        """Load settings from the current process environment."""
        data_dir = os.environ.get("AEROFORGE_DATA_DIR")
        return cls(data_dir=Path(data_dir)) if data_dir is not None else cls()
