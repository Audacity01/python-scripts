from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import pytest

import duplicate_finder
from duplicate_finder import find_duplicates


def test_finds_duplicates_by_content(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_bytes(b"same content")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.txt").write_bytes(b"same content")
    (tmp_path / "c.txt").write_bytes(b"same size!!!")  # same size, different bytes
    (tmp_path / "empty1").write_bytes(b"")
    (tmp_path / "empty2").write_bytes(b"")
    groups = find_duplicates(tmp_path)
    assert len(groups) == 1
    assert groups[0].paths == (tmp_path / "a.txt", tmp_path / "sub" / "b.txt")
    assert groups[0].reclaimable == len(b"same content")


def test_only_same_size_files_are_hashed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "a").write_bytes(b"1")
    (tmp_path / "b").write_bytes(b"22")
    (tmp_path / "c").write_bytes(b"333")
    hashed: list[Path] = []

    def recording_hash(path: Path) -> str:
        hashed.append(path)
        return "x"

    monkeypatch.setattr(duplicate_finder, "hash_file", recording_hash)
    assert find_duplicates(tmp_path) == []
    assert hashed == []


def test_min_size_zero_reports_empty_files(tmp_path: Path) -> None:
    (tmp_path / "e1").write_bytes(b"")
    (tmp_path / "e2").write_bytes(b"")
    assert len(find_duplicates(tmp_path, min_size=0)) == 1


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need extra rights on Windows")
def test_symlinks_are_not_duplicates(tmp_path: Path) -> None:
    (tmp_path / "real").write_bytes(b"data")
    (tmp_path / "link").symlink_to(tmp_path / "real")
    assert find_duplicates(tmp_path) == []


def test_junctions_are_not_followed(
    tmp_path: Path, make_junction: Callable[[Path, Path], None]
) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "x.txt").write_bytes(b"same")
    (tmp_path / "y.txt").write_bytes(b"same")
    # "a_alias" is listed before "real", so a walk that followed it would report the file under
    # the alias path and skip the real one as an extra hard link. (A junction loop is not used
    # here: without the fix it would make this test hang instead of fail.)
    make_junction(tmp_path / "a_alias", tmp_path / "real")
    groups = find_duplicates(tmp_path)
    assert [group.paths for group in groups] == [(tmp_path / "real" / "x.txt", tmp_path / "y.txt")]


def test_duplicate_finder_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert duplicate_finder.main([str(tmp_path)]) == 0
    assert "No duplicates found." in capsys.readouterr().out
    (tmp_path / "x").write_bytes(b"dup")
    (tmp_path / "y").write_bytes(b"dup")
    assert duplicate_finder.main([str(tmp_path)]) == 0
    assert "1 group(s); 3 B could be reclaimed." in capsys.readouterr().out
    assert duplicate_finder.main([str(tmp_path / "x")]) == 1
