import os

import pytest

from pipeline.build import gate, write_atomic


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


def payload(companies, matches, misses=0):
    return {
        "meta": {"companies_with_results": companies},
        "validation": [{"verdict": "match"}] * matches + [{"verdict": "off by +1"}] * misses,
    }


def test_gate_passes_first_publish_and_normal_changes():
    assert gate(payload(4, 4), None) == []
    assert gate(payload(2, 4), payload(4, 4)) == []
    assert gate(payload(40, 5), payload(4, 4)) == []


def test_gate_refuses_big_drops_and_lost_matches():
    assert gate(payload(1, 3, 1), payload(4, 4)) == [
        "companies with results dropped from 4 to 1",
        "analyst stage matches fell from 4 to 3",
    ]
