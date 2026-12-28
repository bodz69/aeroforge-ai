import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_path_margin():
    from aeroforge.core.fc.path_clear import path_clear

    path, zone = [(0., 0.), (100., 0.)], (50., 23., 20.)
    assert path_clear(path, [zone]) is True and path_clear(path, [(50., 20.9, 20.)]) is False
    assert path_clear(path, [zone], 3.) is True, "exactly radius + margin is clear"
    assert path_clear(path, [zone], 3.5) is False
    assert path_clear(path, [(50., 20.6, 20.)], margin=0.5) is True


if __name__ == "__main__":
    test_path_margin()
