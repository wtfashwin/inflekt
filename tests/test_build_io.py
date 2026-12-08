import os

import pytest

from pipeline.build import write_atomic


def test_write_atomic_replaces_whole_file(tmp_path):
    path = tmp_path / "jcurve.json"
    write_atomic(path, "v1")
    write_atomic(path, "v2")
    assert path.read_text() == "v2"
    assert list(tmp_path.iterdir()) == [path]


def test_failed_write_keeps_last_good_file(tmp_path, monkeypatch):
    path = tmp_path / "jcurve.json"
    path.write_text("last good")
    monkeypatch.setattr(os, "replace", lambda src, dst: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        write_atomic(path, "half")
    assert path.read_text() == "last good"
    assert list(tmp_path.iterdir()) == [path]
