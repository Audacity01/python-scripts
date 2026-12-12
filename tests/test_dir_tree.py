from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

import dir_tree


def test_tree_layout_and_totals(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_bytes(b"x" * 2048)
    (tmp_path / "README.md").write_bytes(b"hi")
    (tmp_path / ".git").mkdir()
    lines, stats = dir_tree.build_tree(tmp_path)
    assert lines[1:] == ["├── src/", "│   └── app.py (2.0 KB)", "└── README.md (2 B)"]
    assert (stats.directories, stats.files, stats.total_bytes) == (1, 2, 2050)


def test_tree_hidden_entries_and_depth(tmp_path: Path) -> None:
    (tmp_path / ".hidden").write_text("x", encoding="utf-8")
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "deep.txt").write_text("x", encoding="utf-8")
    lines, _ = dir_tree.build_tree(tmp_path, max_depth=1, show_hidden=True)
    assert lines[1:] == ["├── a/", "└── .hidden (1 B)"]


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need extra rights on Windows")
def test_tree_does_not_follow_symlink_loops(tmp_path: Path) -> None:
    (tmp_path / "loop").symlink_to(tmp_path, target_is_directory=True)
    lines, stats = dir_tree.build_tree(tmp_path)
    assert lines[1:] == [f"└── loop -> {tmp_path}"]
    assert stats.directories == 0


def test_tree_shows_junctions_without_following_them(
    tmp_path: Path, make_junction: Callable[[Path, Path], None]
) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "f.txt").write_bytes(b"x")
    make_junction(tmp_path / "real" / "loop", tmp_path)  # a loop back to the top
    lines, stats = dir_tree.build_tree(tmp_path)
    assert lines[1:] == ["└── real/", "    ├── f.txt (1 B)", f"    └── loop -> {tmp_path}"]
    assert (stats.directories, stats.files) == (1, 2)


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="needs POSIX permissions, non-root"
)
def test_tree_marks_unreadable_folders(tmp_path: Path) -> None:
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        lines, _ = dir_tree.build_tree(tmp_path)
    finally:
        locked.chmod(0o755)
    assert lines[1:] == ["└── locked/", "    └── [permission denied]"]


def test_dir_tree_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "a.py").write_text("print()", encoding="utf-8")
    assert dir_tree.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "0 directories, 1 files, 7 B total" in out
    assert "Top extensions: .py (1)" in out
    assert dir_tree.main([str(tmp_path / "a.py")]) == 1
