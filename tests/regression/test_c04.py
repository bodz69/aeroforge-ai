"""C04: Packaging and retention for evidence are pending."""

import errno
import os
from pathlib import Path

import pytest

from aeroforge.ops.retention import INDEX_NAME, prune_backups, set_pins


def test_package_retention_policy(tmp_path, monkeypatch):
    old, new = [tmp_path / f"2026120{day}T000000.000000Z" for day in (1, 2)]
    old.mkdir()
    new.mkdir()
    for contents in (None, "{", '{"pinned": ["../outside"]}'):
        index = tmp_path / INDEX_NAME
        if contents is not None:
            index.write_text(contents)
        with pytest.raises((OSError, ValueError)):
            prune_backups(tmp_path, 1)
        assert old.is_dir() and new.is_dir()

    set_pins(tmp_path, {old.name})
    previous = index.read_bytes()

    def denied(*args, **kwargs):
        raise OSError(errno.EACCES, "simulated failure")

    with monkeypatch.context() as patch:
        original_open = os.open

        def open_index(path, *args, **kwargs):
            if path == INDEX_NAME:
                denied()
            return original_open(path, *args, **kwargs)

        patch.setattr(os, "open", open_index)
        with pytest.raises(OSError, match="simulated failure"):
            prune_backups(tmp_path, 1)
    assert old.is_dir() and new.is_dir()
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", denied)
        with pytest.raises(OSError, match="simulated failure"):
            set_pins(tmp_path, set())
    assert Path(index).read_bytes() == previous
    assert set(tmp_path.iterdir()) == {index, old, new}
    assert prune_backups(tmp_path, 1) == []
