import hashlib
import tarfile

import pytest

from pipeline import backup_inputs as bi


def make_root(tmp_path):
    root = tmp_path / "repo"
    (root / "data/manual/sub").mkdir(parents=True)
    (root / "data/validation").mkdir(parents=True)
    (root / "data/manual/a.csv").write_bytes(b"x,y\n1,2\n")
    (root / "data/manual/sub/b.csv").write_bytes(b"\x00\x01binary")
    (root / "data/validation/v.csv").write_bytes(b"v\n")
    return root


def test_round_trip(tmp_path):
    root = make_root(tmp_path)
    archive, count, size = bi.backup(root, tmp_path / "out")
    assert count == 3 and size == 8 + 8 + 2
    restore = tmp_path / "restore"
    with tarfile.open(archive) as tar:
        names = tar.getnames()
        tar.extractall(restore, filter="data")
    assert names == sorted(names)
    for name in names:
        assert (restore / name).read_bytes() == (root / name).read_bytes()
    line = archive.with_name(archive.name + ".sha256").read_text()
    assert line == f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n"
    assert not list((tmp_path / "out").glob("*.part"))


def test_refuses_out_inside_root(tmp_path):
    root = make_root(tmp_path)
    with pytest.raises(bi.BackupError, match="inside the repo"):
        bi.backup(root, root / "backups")
    assert not (root / "backups").exists()


def test_missing_source_folder_fails(tmp_path):
    root = make_root(tmp_path)
    (root / "data/validation/v.csv").unlink()
    (root / "data/validation").rmdir()
    with pytest.raises(bi.BackupError, match="data/validation"):
        bi.backup(root, tmp_path / "out")


def test_verify_failure_removes_archive(tmp_path, monkeypatch):
    root = make_root(tmp_path)
    real = bi.sha256_of
    calls = {"n": 0}

    def flaky(path):
        calls["n"] += 1
        # call 1 hashes the archive; later calls hash sources during verify
        return "0" * 64 if calls["n"] == 2 else real(path)

    monkeypatch.setattr(bi, "sha256_of", flaky)
    out = tmp_path / "out"
    with pytest.raises(bi.BackupError, match="checksum mismatch"):
        bi.backup(root, out)
    assert list(out.iterdir()) == []
