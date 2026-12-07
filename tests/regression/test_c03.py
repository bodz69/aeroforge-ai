"""C03: Evidence retention is pending."""

import pytest

from aeroforge.ops.retention import prune_backups, set_pins


def test_evidence_retention(tmp_path):
    root = tmp_path / "backups"
    set_pins(root, set())
    old, middle, new = [root / f"2026120{day}T000000.000000Z" for day in (1, 2, 3)]
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "keep"
    sentinel.write_text("safe")
    old.symlink_to(outside, target_is_directory=True)
    middle.mkdir()
    new.mkdir()
    with pytest.raises(ValueError):
        prune_backups(root, 1)
    assert sentinel.read_text() == "safe"
    assert middle.is_dir()
    old.unlink()
    old.mkdir()
    (old / "linked").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="Symlink"):
        prune_backups(root, 1)
    assert middle.is_dir()
    (old / "linked").unlink()
    alias = tmp_path / "linked-root"
    alias.symlink_to(root, target_is_directory=True)
    with pytest.raises(ValueError, match="Symlink"):
        prune_backups(alias, 1)
    set_pins(root, {old.name})
    assert prune_backups(root, 1) == [middle]
    assert old.is_dir() and new.is_dir()
    assert sentinel.read_text() == "safe"
