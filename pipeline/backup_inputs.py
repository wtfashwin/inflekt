"""Copy the hand-made inputs into a checked archive outside the repo.

Usage (from the repo root):
    .venv/bin/python -I -m pipeline.backup_inputs --out DIR
Restore with: tar -xzf ARCHIVE -C <repo>
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ("data/manual", "data/validation")


class BackupError(Exception):
    pass


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_files(root: Path) -> dict[str, Path]:
    """Archive member name -> source file, for every file under the source folders."""
    found: dict[str, Path] = {}
    for rel in SOURCES:
        folder = root / rel
        if not folder.is_dir():
            raise BackupError(f"missing source folder: {rel}")
        for path in folder.rglob("*"):
            if path.is_dir() and not path.is_symlink():
                continue
            if not path.is_file():
                raise BackupError(f"not a regular file, cannot back up: {path.relative_to(root)}")
            found[path.relative_to(root).as_posix()] = path
    if not found:
        raise BackupError("no files found in data/manual or data/validation")
    return dict(sorted(found.items()))


def check_out_dir(root: Path, out: Path) -> None:
    root, out = root.resolve(), out.resolve()
    if out == root or root in out.parents:
        raise BackupError(
            f"{out} is inside the repo. A copy inside the repo is lost with `git clean` "
            "and could be committed. Choose a folder outside it."
        )


def fsync_file(path: Path) -> None:
    with path.open("rb") as handle:
        os.fsync(handle.fileno())


def verify(archive: Path, files: dict[str, Path]) -> None:
    with tarfile.open(archive, "r:gz") as tar:
        members = {m.name: m for m in tar.getmembers()}
        if set(members) != set(files):
            raise BackupError("archive members differ from the source files")
        for name, src in files.items():
            handle = tar.extractfile(members[name])
            if handle is None:
                raise BackupError(f"cannot read {name} from the archive")
            digest = hashlib.sha256()
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
            if digest.hexdigest() != sha256_of(src):
                raise BackupError(f"checksum mismatch for {name}")


def backup(root: Path, out: Path) -> tuple[Path, int, int]:
    check_out_dir(root, out)
    files = source_files(root)
    out.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = out / f"inflekt-inputs-{stamp}.tar.gz"
    part = archive.with_name(archive.name + ".part")
    sums = archive.with_name(archive.name + ".sha256")
    if archive.exists() or part.exists():
        raise BackupError(f"{archive.name} already exists; run again")
    try:
        with tarfile.open(part, "w:gz", dereference=True) as tar:
            for name, src in files.items():
                tar.add(src, arcname=name, recursive=False)
        fsync_file(part)
        os.replace(part, archive)
        sums.write_text(f"{sha256_of(archive)}  {archive.name}\n", encoding="utf-8")
        fsync_file(sums)
        verify(archive, files)
    except BaseException:
        for leftover in (part, archive, sums):
            leftover.unlink(missing_ok=True)
        raise
    return archive, len(files), sum(p.stat().st_size for p in files.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path, help="folder outside the repo")
    args = parser.parse_args()
    try:
        archive, count, size = backup(ROOT, args.out.expanduser())
    except (BackupError, OSError) as err:
        print(f"backup failed: {err}", file=sys.stderr)
        return 1
    print(f"archive: {archive}")
    print(f"files: {count}, bytes: {size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
