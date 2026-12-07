from pathlib import Path

import pytest

from aeroforge.config import Settings


def test_data_dir_defaults_to_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AEROFORGE_DATA_DIR", raising=False)

    assert Settings.from_env().data_dir == Path("./var")


def test_data_dir_reads_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data_dir = tmp_path / "aero data"
    monkeypatch.setenv("AEROFORGE_DATA_DIR", str(data_dir))

    assert Settings.from_env().data_dir == data_dir
