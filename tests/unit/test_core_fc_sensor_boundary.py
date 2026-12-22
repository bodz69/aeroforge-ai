import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from importlib import import_module

from aeroforge.core.fc.reading import Reading


def test_sensor_boundary() -> None:
    for name in ("controller", "frame", "measurements"):
        module = import_module("aeroforge.core.fc." + name)
        assert module.Reading is Reading, name
        assert "sim6" not in Path(module.__file__).read_text()


if __name__ == "__main__":
    test_sensor_boundary()
