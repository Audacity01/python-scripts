from __future__ import annotations

from pathlib import Path

import pytest

from file_organizer import category_for, main, plan_moves, unique_target


def make_files(folder: Path, *names: str) -> None:
    for name in names:
        (folder / name).write_text(name, encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "category"),
    [("a.JPG", "Images"), ("b.pdf", "Documents"), ("c.py", "Code"), ("d.xyz", "Other")],
)
def test_category_for(name: str, category: str) -> None:
    assert category_for(Path(name)) == category


def test_dry_run_changes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    make_files(tmp_path, "photo.png", "notes.txt")
    assert main([str(tmp_path), "--dry-run"]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["notes.txt", "photo.png"]
    assert "2 file(s) would be moved" in capsys.readouterr().out


def test_moves_files_and_skips_hidden_and_extensionless(tmp_path: Path) -> None:
    make_files(tmp_path, "photo.png", "notes.txt", ".env", "Makefile")
    (tmp_path / "folder.png").mkdir()
    assert main([str(tmp_path)]) == 0
    assert (tmp_path / "Images" / "photo.png").read_text(encoding="utf-8") == "photo.png"
    assert (tmp_path / "Documents" / "notes.txt").exists()
    assert (tmp_path / ".env").exists()
    assert (tmp_path / "Makefile").exists()
    assert (tmp_path / "folder.png").is_dir()


def test_never_overwrites_existing_files(tmp_path: Path) -> None:
    (tmp_path / "Documents").mkdir()
    (tmp_path / "Documents" / "notes.txt").write_text("old", encoding="utf-8")
    make_files(tmp_path, "notes.txt")
    assert main([str(tmp_path)]) == 0
    assert (tmp_path / "Documents" / "notes.txt").read_text(encoding="utf-8") == "old"
    assert (tmp_path / "Documents" / "notes (1).txt").read_text(encoding="utf-8") == "notes.txt"


def test_failed_moves_are_reported_and_leave_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_files(tmp_path, "photo.png", "notes.txt")
    (tmp_path / "Images").write_text("a file, not a folder", encoding="utf-8")
    assert main([str(tmp_path)]) == 1
    captured = capsys.readouterr()
    assert "failed photo.png" in captured.err
    assert "Organized 1 file(s), 1 failed." in captured.out
    assert (tmp_path / "photo.png").read_text(encoding="utf-8") == "photo.png"
    assert (tmp_path / "Documents" / "notes.txt").exists()


def test_separate_destination(tmp_path: Path) -> None:
    source, dest = tmp_path / "in", tmp_path / "out"
    source.mkdir()
    make_files(source, "song.mp3")
    assert main([str(source), "--dest", str(dest)]) == 0
    assert (dest / "Audio" / "song.mp3").exists()


def test_plan_and_unique_target(tmp_path: Path) -> None:
    make_files(tmp_path, "a.txt")
    moves = plan_moves(tmp_path, tmp_path)
    assert [move.target for move in moves] == [tmp_path / "Documents" / "a.txt"]
    taken = {tmp_path / "x.txt", tmp_path / "x (1).txt"}
    assert unique_target(tmp_path / "x.txt", taken) == tmp_path / "x (2).txt"


def test_source_must_be_a_directory(tmp_path: Path) -> None:
    assert main([str(tmp_path / "missing")]) == 1


def test_source_is_required() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([])
    assert exit_info.value.code == 2
